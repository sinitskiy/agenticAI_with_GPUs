"""AWS runner. EC2, auto-provisioned.

Config only supplies region, instance_type, key_name, pem and profile -- no
AMI, security group or subnet. Those are discovered or created automatically
at submit time, cached in jobs.jsonl so repeat runs do not recreate them:

  * AMI: looked up live via AWS's own published SSM parameter for the
    current Deep Learning Base GPU AMI (Ubuntu, NVIDIA driver preinstalled),
    rather than a hardcoded id that goes stale or is wrong for the region.
  * VPC/subnet: the account's default VPC and any one of its subnets.
  * Security group: found by a fixed tag if one already exists from a
    previous run; otherwise created once, allowing inbound SSH only from
    this machine's current public IP (fetched at call time, since it is not
    static).

EC2, not Batch -- no queue needed, cancel() stops the meter directly.
One instance per job; run_id returned by submit() is the instance id.
Billing is wall-clock, launch to termination -- boot and idle included.
cancel() is destructive: fetch() before cancel() if you want the output.
GPU quota defaults to zero on new accounts; an over-quota request fails
immediately at submit(), unlike Slurm which accepts and then never runs it.

Two separate things can refuse a GPU instance, and they look nothing alike.
A quota of zero is refused at submit() with a quota error code, and is raised
as such below. The AWS Free Plan is refused earlier and harder: it denies EC2
account-wide under a service control policy, so even the read-only probe in
connect() fails, and approving a quota increase does not clear it. connect()
names that case explicitly, because the raw boto error says only
"UnauthorizedOperation ... explicit deny in a service control policy", which
reads like a credentials problem and has already cost this project two days.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from .base import (Runner, RunnerError, DONE, FAILED, PENDING, RUNNING,
                   UNKNOWN, FETCH_DIR, ROOT)

try:
    import boto3
    from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError
except ImportError:
    boto3 = None

_SSH_SENTINEL_DONE = "job.exit"
_SSH_SENTINEL_PID = "job.pid"
_SSH_SENTINEL_LOG = "job.log"
_SG_NAME = "agenticai-connector-ssh"

_GPU_COUNTS = {
    "g4dn.xlarge": 1, "g4dn.2xlarge": 1, "g4dn.4xlarge": 1,
    "g5.xlarge": 1, "g5.2xlarge": 1, "g5.4xlarge": 1, "g5.12xlarge": 4,
    "p3.2xlarge": 1, "p3.8xlarge": 4, "p4d.24xlarge": 8,
}

_DLAMI_SSM_PARAM = ("/aws/service/deeplearning/ami/x86_64/"
                    "base-oss-nvidia-driver-gpu-ubuntu-22.04/latest/ami-id")

_QUOTA_ERRORS = {"VcpuLimitExceeded", "InstanceLimitExceeded", "InsufficientInstanceCapacity"}


class EC2Runner(Runner):
    name = "aws"

    REQUIRED = ("region", "instance_type", "key_name", "pem", "profile")

    def connect(self) -> None:
        if boto3 is None:
            raise RunnerError("boto3 is not installed. `pip3 install boto3` to use --runner aws.")

        missing = [k for k in self.REQUIRED if not self.cfg.get(k)]
        if missing:
            raise RunnerError(
                f"connector_config.json -> runners.aws is missing: {', '.join(missing)}")

        key = Path(os.path.expanduser(self.cfg["pem"]))
        if not key.exists():
            raise RunnerError(f".pem not found: {key}")
        if shutil.which("ssh") is None:
            raise RunnerError("`ssh` not found on PATH.")
        if (key.stat().st_mode & 0o077) and os.name != "nt":
            raise RunnerError(f"{key} is readable by group/other. Fix with: chmod 600 {key}")

        self.key = str(key)
        self.ssh_user = self.cfg.get("ssh_user", "ubuntu")

        try:
            session = boto3.Session(profile_name=self.cfg["profile"])
            self.ec2 = session.client("ec2", region_name=self.cfg["region"])
            self.ssm = session.client("ssm", region_name=self.cfg["region"])
            self.ec2.describe_availability_zones()
        except NoCredentialsError as e:
            raise RunnerError(
                f"no credentials for profile '{self.cfg['profile']}'. "
                f"Set up with: aws configure --profile {self.cfg['profile']}") from e
        except (ClientError, BotoCoreError) as e:
            # describe_availability_zones is a read with no side effects, so a
            # deny here is not about this call: the account is refusing EC2
            # outright. On the AWS Free Plan that is a service control policy
            # the account holder cannot see or edit, GPU instance types are
            # blocked account-wide, and an approved quota increase does not
            # clear it -- confirmed by AWS, Dec 2026. Left as the raw boto
            # message it reads as bad credentials, which is where the two days
            # go. Name the plan instead.
            if self._is_scp_deny(e):
                raise RunnerError(
                    "AWS refused a read-only call under a service control policy.\n"
                    "If this account is on the AWS Free Plan, that is the cause: the "
                    "plan blocks GPU instance types account-wide and a quota increase "
                    "will not clear it.\n"
                    "Fix: move the account to the Paid Plan in the Billing console "
                    "(existing Free Plan credits carry over), or use an "
                    "organisation-managed account.\n"
                    "See compute/RUNBOOK_aws.md.\n"
                    f"Underlying error: {e}") from e
            raise RunnerError(f"cannot reach AWS as configured: {e}") from e

        self.audit("connect", f"profile={self.cfg['profile']} region={self.cfg['region']}", 0)

    @staticmethod
    def _is_scp_deny(exc) -> bool:
        """True when AWS refused the call under a service control policy.

        Matched on the message rather than the error code: the code is the
        generic UnauthorizedOperation, and only the message says the denial
        came from an SCP rather than from this identity's own permissions.
        """
        text = str(exc)
        return "UnauthorizedOperation" in text and "service control policy" in text

    def describe(self) -> str:
        return (f"aws  profile={self.cfg.get('profile')}  region={self.cfg.get('region')}  "
                f"instance_type={self.cfg.get('instance_type')}")

    def _latest_ami(self) -> str:
        resp = self.ssm.get_parameter(Name=_DLAMI_SSM_PARAM)
        return resp["Parameter"]["Value"]

    def _default_subnet(self):
        vpcs = self.ec2.describe_vpcs(Filters=[{"Name": "is-default", "Values": ["true"]}])
        if not vpcs["Vpcs"]:
            raise RunnerError("no default VPC on this account -- a subnet must be created manually.")
        vpc_id = vpcs["Vpcs"][0]["VpcId"]
        subnets = self.ec2.describe_subnets(
            Filters=[{"Name": "vpc-id", "Values": [vpc_id]}, {"Name": "default-for-az", "Values": ["true"]}])
        if not subnets["Subnets"]:
            raise RunnerError(f"default VPC {vpc_id} has no default subnet.")
        return subnets["Subnets"][0]["SubnetId"], vpc_id

    def _my_ip(self) -> str:
        with urllib.request.urlopen("https://checkip.amazonaws.com", timeout=10) as r:
            return r.read().decode().strip() + "/32"

    def _security_group(self, vpc_id: str) -> str:
        existing = self.ec2.describe_security_groups(
            Filters=[{"Name": "group-name", "Values": [_SG_NAME]}, {"Name": "vpc-id", "Values": [vpc_id]}])
        if existing["SecurityGroups"]:
            sg_id = existing["SecurityGroups"][0]["GroupId"]
            my_ip = self._my_ip()
            try:
                self.ec2.authorize_security_group_ingress(
                    GroupId=sg_id, IpPermissions=[{
                        "IpProtocol": "tcp", "FromPort": 22, "ToPort": 22,
                        "IpRanges": [{"CidrIp": my_ip}],
                    }])
            except ClientError as e:
                if "InvalidPermission.Duplicate" not in str(e):
                    raise
            return sg_id

        my_ip = self._my_ip()
        created = self.ec2.create_security_group(
            GroupName=_SG_NAME, Description="SSH access for the agentic-AI compute connector",
            VpcId=vpc_id)
        sg_id = created["GroupId"]
        self.ec2.authorize_security_group_ingress(
            GroupId=sg_id, IpPermissions=[{
                "IpProtocol": "tcp", "FromPort": 22, "ToPort": 22,
                "IpRanges": [{"CidrIp": my_ip}],
            }])
        self.audit("provision", f"created security group {sg_id} for {my_ip}", 0)
        return sg_id

    def _ssh_args(self, ip: str):
        return ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15",
                "-o", "StrictHostKeyChecking=accept-new", "-i", self.key,
                f"{self.ssh_user}@{ip}"]

    def _scp_args(self, ip: str):
        return ["scp", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15",
                "-o", "StrictHostKeyChecking=accept-new", "-i", self.key]

    def _remote(self, ip, command, *, stdin=None, check=False, timeout=60, action="remote"):
        # subprocess.TimeoutExpired carries the full argv, which here includes
        # `-i <private key path>` and the login user. Letting it propagate
        # prints all of that in the traceback, and transcripts get archived to
        # shared storage (error 28 in analysis/errors_found_in_AI_results.md).
        # Report the host and the timeout only.
        try:
            proc = subprocess.run(
                self._ssh_args(ip) + [command],
                input=stdin.encode("utf-8") if stdin is not None else None,
                capture_output=True, timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            self.audit(action, f"{ip} {command[:120]}".strip(), 124)
            raise RunnerError(
                f"remote command timed out after {timeout}s on {ip}") from None
        out = (proc.stdout or b"").decode("utf-8", errors="replace")
        err = (proc.stderr or b"").decode("utf-8", errors="replace")
        self.audit(action, f"{ip} {command[:120]}".strip(), proc.returncode)
        if check and proc.returncode != 0:
            raise RunnerError(f"remote command failed on {ip} ({proc.returncode}): {err.strip()}")
        proc.stdout, proc.stderr = out, err
        return proc

    def _wait_for_ssh(self, ip, timeout=180):
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                if self._remote(ip, "echo ok", timeout=10, action="probe").returncode == 0:
                    return True
            except RunnerError:
                # A probe timing out is the expected case while the instance is
                # still booting, not a failure of the wait itself.
                pass
            time.sleep(5)
        return False

    def _instance_state(self, run_id):
        try:
            resp = self.ec2.describe_instances(InstanceIds=[run_id])
        except ClientError as e:
            if "InvalidInstanceID.NotFound" in str(e):
                return "terminated", None
            raise RunnerError(f"describe_instances failed for {run_id}: {e}") from e
        reservations = resp.get("Reservations", [])
        if not reservations or not reservations[0].get("Instances"):
            return "terminated", None
        inst = reservations[0]["Instances"][0]
        return inst["State"]["Name"], inst.get("PublicIpAddress")

    def _find_ip(self, run_id):
        for rec in self.load_runs(self.name):
            if rec.get("job_id") == run_id and rec.get("public_ip"):
                return rec["public_ip"]
        _, ip = self._instance_state(run_id)
        return ip

    def submit(self, script: Path, opts: dict) -> str:
        if not script.exists():
            raise RunnerError(f"script not found: {script}")

        instance_type = opts.get("instance_type") or self.cfg["instance_type"]
        ami = self._latest_ami()
        subnet_id, vpc_id = self._default_subnet()
        sg_id = self._security_group(vpc_id)

        try:
            resp = self.ec2.run_instances(
                ImageId=ami, InstanceType=instance_type, KeyName=self.cfg["key_name"],
                SecurityGroupIds=[sg_id], SubnetId=subnet_id, MinCount=1, MaxCount=1,
                BlockDeviceMappings=[{"DeviceName": "/dev/sda1",
                                      "Ebs": {"VolumeSize": self.cfg.get("root_volume_gb", 100),
                                              "DeleteOnTermination": True}}],
                TagSpecifications=[{"ResourceType": "instance",
                                    "Tags": [{"Key": "Name", "Value": f"job-{script.stem}"}]}],
            )
        except ClientError as e:
            code = e.response.get("Error", {}).get("Code", "")
            if code in _QUOTA_ERRORS:
                raise RunnerError(
                    f"{code}: AWS will not satisfy this request. GPU instance quota "
                    f"defaults to 0 on new accounts -- the increase is a support ticket "
                    f"that can take days to approve. Check Service Quotas -> EC2 -> "
                    f"'Running On-Demand G and VT instances' before relying on AWS as "
                    f"a same-day fallback.") from e
            # A launch can also be denied by the account's plan rather than by
            # its quota. connect() normally catches this first, so reaching it
            # here means the deny is on run_instances specifically -- a plan or
            # policy that permits reads but not launches.
            if self._is_scp_deny(e):
                raise RunnerError(
                    f"AWS denied the launch of {instance_type} under a service control "
                    f"policy. On the AWS Free Plan, GPU instance types are blocked "
                    f"account-wide regardless of quota. Move the account to the Paid "
                    f"Plan or use an organisation-managed account; see "
                    f"compute/RUNBOOK_aws.md.\nUnderlying error: {e}") from e
            raise RunnerError(f"run_instances rejected the request: {e}") from e

        run_id = resp["Instances"][0]["InstanceId"]
        self.audit("submit", f"{run_id} {instance_type} ami={ami}", 0)

        ip = None
        deadline = time.time() + 180
        while time.time() < deadline:
            state, ip = self._instance_state(run_id)
            if state == "running" and ip:
                break
            time.sleep(5)
        if not ip:
            raise RunnerError(f"{run_id} did not reach running+IP within 180s.")

        self.record_run({
            "job_id": run_id, "script": script.name, "instance_type": instance_type,
            "ami": ami, "security_group": sg_id, "subnet": subnet_id, "public_ip": ip,
            "submitted_utc": datetime.now(timezone.utc).isoformat(),
            "label": opts.get("label") or "",
        })

        if not self._wait_for_ssh(ip):
            raise RunnerError(f"{run_id} running at {ip} but SSH never came up -- "
                              f"check the security group allows inbound 22 from this IP.")

        home = f"/home/{self.ssh_user}"
        remote_script = f"{home}/job.sh"
        text = script.read_text(encoding="utf-8").replace("\r\n", "\n")
        self._remote(ip, f"cat > {remote_script} && chmod +x {remote_script}",
                     stdin=text, check=True, action="push")

        # Stage the recording module beside the job, as hpc.py does, so the job
        # imports the same code the operator reads. Without it the job's first
        # `import emit` raises ModuleNotFoundError -- and unlike Slurm, where a
        # failed job releases the allocation at once, an EC2 instance bills
        # until cancel() stops the meter.
        self._remote(
            ip, f"cat > {home}/emit.py",
            stdin=(ROOT / "emit.py").read_text(
                encoding="utf-8").replace("\r\n", "\n"),
            check=True, action="push")

        # Upload the profile under its own name. It went up as
        # emit_profile.json, but emit's directory walk looks for
        # PROFILE_FILENAME ("rules.json"), so that copy could never be found.
        profile_remote = ""
        if self.profile is not None and self.profile.exists():
            profile_remote = f"{home}/{self.profile.name}"
            self._remote(ip, f"cat > {profile_remote}",
                         stdin=self.profile.read_text(encoding="utf-8"),
                         check=True, action="push")

        # The recording module reads these from the environment, never from a
        # caller. Exported here so a job script that forgets to declare them
        # still records, instead of failing at its first record or -- worse --
        # recording nothing and reading later as absence. Mirrors hpc.py
        # `_env_exports`. RUN_DIR is not created here: emit makes it itself.
        env = [f'PYTHONPATH="{home}:$PYTHONPATH"']
        if self.run_id:
            env.append(f'RUN_ID="{self.run_id}"')
            env.append(f'RUN_DIR="{home}/runs/{self.run_id}"')
        if profile_remote:
            env.append(f'EMIT_PROFILE="{profile_remote}"')
        run_id_env = " ".join(env) + " "
        self._remote(
            ip,
            f"nohup bash -lc '{run_id_env}{remote_script} "
            f"> /home/{self.ssh_user}/{_SSH_SENTINEL_LOG} 2>&1; "
            f"echo $? > /home/{self.ssh_user}/{_SSH_SENTINEL_DONE}' "
            f">/dev/null 2>&1 & echo $! > /home/{self.ssh_user}/{_SSH_SENTINEL_PID}",
            check=True, action="start",
        )
        return run_id

    def status(self, run_id: str) -> str:
        state, ip = self._instance_state(run_id)
        if state == "pending":
            return PENDING
        if state == "terminated":
            return UNKNOWN
        if state in ("shutting-down", "stopped", "stopping"):
            return PENDING
        if state != "running" or not ip:
            return UNKNOWN

        if self._remote(ip, "echo ok", timeout=10, action="status").returncode != 0:
            return PENDING

        exit_code = self._remote(
            ip, f"cat /home/{self.ssh_user}/{_SSH_SENTINEL_DONE} 2>/dev/null",
            action="status").stdout.strip()
        if exit_code != "":
            return DONE if exit_code == "0" else FAILED

        alive = self._remote(
            ip, f"kill -0 $(cat /home/{self.ssh_user}/{_SSH_SENTINEL_PID} 2>/dev/null) 2>/dev/null",
            action="status")
        return RUNNING if alive.returncode == 0 else FAILED

    def logs(self, run_id: str, tail: int = 0) -> str:
        ip = self._find_ip(run_id)
        if not ip:
            return f"no IP on record for {run_id}"
        path = f"/home/{self.ssh_user}/{_SSH_SENTINEL_LOG}"
        cmd = f"tail -n {tail} {path}" if tail else f"cat {path}"
        proc = self._remote(ip, cmd, timeout=60, action="logs")
        return proc.stdout or f"no log yet at {path}"

    def fetch(self, run_id: str, dest: Path = None):
        ip = self._find_ip(run_id)
        if not ip:
            raise RunnerError(f"no IP on record for {run_id}; cannot fetch")
        dest = Path(dest or FETCH_DIR) / run_id
        dest.mkdir(parents=True, exist_ok=True)

        got = []
        for remote_name in (_SSH_SENTINEL_LOG, _SSH_SENTINEL_DONE):
            local = dest / remote_name
            proc = subprocess.run(
                self._scp_args(ip) + [f"{self.ssh_user}@{ip}:/home/{self.ssh_user}/{remote_name}",
                                      str(local)], capture_output=True, timeout=120)
            if proc.returncode == 0 and local.exists():
                got.append(local)

        has_outputs = self._remote(
            ip, f"test -d /home/{self.ssh_user}/outputs && echo yes", action="fetch").stdout.strip()
        if has_outputs == "yes":
            proc = subprocess.run(
                self._scp_args(ip) + ["-r", f"{self.ssh_user}@{ip}:/home/{self.ssh_user}/outputs",
                                      str(dest)], capture_output=True, timeout=600)
            if proc.returncode == 0:
                got.extend(p for p in (dest / "outputs").rglob("*") if p.is_file())

        self.audit("fetch", f"{run_id} -> {len(got)} file(s)", 0)
        return got

    def cancel(self, run_id: str) -> None:
        try:
            self.ec2.terminate_instances(InstanceIds=[run_id])
        except ClientError as e:
            raise RunnerError(f"terminate_instances failed for {run_id}: {e}") from e
        self.record_run({"event": "terminated", "job_id": run_id,
                         "terminated_utc": datetime.now(timezone.utc).isoformat()})
        self.audit("cancel", run_id, 0)

    def cost(self, run_ids):
        if not run_ids:
            return []
        records = self.load_runs(self.name)
        launched, terminated = {}, {}
        for rec in records:
            jid = rec.get("job_id")
            if jid in run_ids and rec.get("submitted_utc"):
                launched[jid] = (rec["submitted_utc"], rec.get("instance_type", ""))
            if jid in run_ids and rec.get("event") == "terminated":
                terminated[jid] = rec["terminated_utc"]

        rows, now = [], datetime.now(timezone.utc)
        for run_id in run_ids:
            if run_id not in launched:
                continue
            start_s, instance_type = launched[run_id]
            start = datetime.fromisoformat(start_s)
            if run_id in terminated:
                end, state = datetime.fromisoformat(terminated[run_id]), "terminated"
            else:
                state, _ = self._instance_state(run_id)
                end = now
            secs = max(0.0, (end - start).total_seconds())
            ngpu = _GPU_COUNTS.get(instance_type, 1)
            rows.append({"run_id": run_id, "state": state, "end": end.isoformat(),
                         "elapsed_s": secs, "ngpu": ngpu, "gpu_hours": secs * ngpu / 3600.0})
        return rows