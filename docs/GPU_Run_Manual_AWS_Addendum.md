# Running Agentic AI on AWS — Addendum to the Step-by-Step Manual

**Scope:** this document covers the **AWS backend** of the compute connector
(`agenticAI_with_GPUs/compute/runners/aws.py`), as a companion to the existing
step-by-step manual, which documents the HPC/Explorer path. Use this addendum
when Explorer's queue is long or unavailable, as an alternative compute
backend with the same `connector.py` interface.

**Status:** as of this writing, `AGENTS_aws.md` in this repo notes the
connector's AWS runner is a placeholder stub (every method raises), with no
verified instance type, quota procedure, or run on record. This addendum
covers the **account and config side** of using AWS as a backend — steps
that are true regardless of the runner's current implementation state, and
that whoever finishes the runner will need regardless. Once a working runner
lands, this document's setup steps (1–3) should still apply as written;
sections 4–6 (running a job, the quota-error behavior, open items) should be
re-verified against the actual implementation before being treated as fact.

---

## 1. Why a second backend

Explorer (HPC) is the primary, working backend. AWS exists as a fallback when
the cluster queue is long or a GPU type isn't available there. It is **not**
free — unlike the class's HPC allocation, AWS GPU instances are billed
per-hour from launch to termination, on whoever's personal AWS account is
configured. Budget accordingly before using it for a real run.

## 2. One-time account setup (per person using this backend)

This has to be done once per AWS account, not once per project:

1. Create an AWS account (requires a payment method, even if usage stays
   within free credits).
2. Create an IAM user with EC2 permissions — do not use the root account's
   own keys day to day.
3. Configure a named CLI profile locally: `aws configure --profile <name>`.
4. Request a GPU instance quota increase (Service Quotas → EC2 → "Running
   On-Demand G and VT instances"). **This step can take hours to days to
   approve and should be submitted first, before anything else.**
5. Create an EC2 key pair (`.pem` file) and a security group allowing inbound
   SSH from your own IP only.
6. Note a GPU-capable AMI id (e.g. a Deep Learning AMI) and a subnet id in
   your default VPC.

## 3. Config fields

Fill in the `"aws"` block of `connector_config.json`:

```json
"aws": {
  "profile": "<your IAM CLI profile name>",
  "region": "us-east-1",
  "instance_type": "g4dn.xlarge",
  "ami": "<AMI id>",
  "key_name": "<EC2 key pair name>",
  "key_path": "~/.ssh/<your-key>.pem",
  "security_group": "<security group id>",
  "subnet": "<subnet id>"
}
```

Credentials themselves are never stored in this file, they live in the named
AWS CLI profile instead.

## 4. Running a job

Identical command shape to the HPC backend, with `--runner aws`:

```
python connector.py check --runner aws
python connector.py submit smoke_gpu.sbatch --runner aws
python connector.py watch <id>
python connector.py logs <id>
python connector.py fetch <id>
python connector.py cancel <id>
```

**Always run `cancel` the moment you're done with an instance** — this is
what stops billing. Unlike Explorer, nothing here is shared or free; an
instance left running keeps charging per hour.

## 5. The one behavioral difference from HPC worth knowing

On Explorer, an over-quota job is *accepted* and then sits in the queue
forever ("pending" with no actual progress). On AWS, an over-quota request
**fails immediately** at `submit()` with a clear error, rather than appearing
to succeed and then silently never running. If you see a quota-related error
right away, that's expected behavior, not a bug, it means the GPU quota
increase (step 4 above) hasn't been approved yet.

## 6. What's still open

- No completed live run yet, and as of this writing the connector's AWS
  runner itself is a stub per `AGENTS_aws.md`, this addendum documents the
  account-side setup only; the run commands in section 4 assume a working
  runner and should be re-checked once one is confirmed in this repo.
- RunPod (the other fallback backend) is similarly incomplete; AWS and
  RunPod should not be assumed interchangeable in reliability until both
  have a real run behind them.

---

*Addendum to the manual covered by Week 5 §6 ("Run manual for bio students").
Documents the AWS backend added as this project's alternative compute path.*
