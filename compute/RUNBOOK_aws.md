# RUNBOOK: AWS backend

Companion to `RUNBOOK_hpc.md` and `RUNBOOK_runpod.md`. Covers setup,
day-to-day commands, troubleshooting, and the current known blocker for the
AWS runner (`runners/aws.py`).

## Setup

One-time account setup is covered step by step in
`step-by-step-manual-aws.md`. Summary of what it requires:

- An AWS account with a GPU instance quota increase approved
  ("Running On-Demand G and VT instances").
- An IAM user with `AmazonEC2FullAccess`, configured as a named CLI profile
  (`aws configure --profile <name>`) — never raw keys in
  `connector_config.json`.
- An EC2 key pair (`.pem`), `chmod 600`.
- `boto3` installed (`pip3 install boto3`).

`connector_config.json → runners.aws` only needs: `region`,
`instance_type`, `key_name`, `pem`, `profile`. The AMI, VPC/subnet, and
security group are discovered or created automatically at submit time (see
"How it works" below) and cached in `jobs.jsonl` so repeat runs reuse them.

## Day-to-day commands

Identical shape to every other backend:

```
python3 connector.py --runner aws check
python3 connector.py --runner aws submit <script.sbatch-or-.sh>
python3 connector.py watch <id>
python3 connector.py logs <id>
python3 connector.py fetch <id>
python3 connector.py cancel <id>
python3 connector.py ledger
```

**Always `cancel` the moment you're done with an instance** — this is what
stops billing. There is no free/shared allocation here; every GPU-hour is
billed to the account's own card or credits.

## How it works

- **AMI**: looked up live via AWS's published SSM parameter for the current
  Deep Learning Base GPU AMI (Ubuntu + NVIDIA driver preinstalled), not a
  hardcoded id.
- **VPC/subnet**: the account's default VPC and one of its default subnets.
- **Security group**: found by a fixed name/tag if one already exists from a
  prior run on this account; otherwise created once, allowing inbound SSH
  only from the machine's current public IP at the time of creation. If your
  public IP changes (e.g. switching networks), a fresh `submit()` call
  re-authorizes the new IP automatically.
- **run_id**: the EC2 instance id. One instance per job.
- **Job completion**: tracked via a sentinel file (`job.exit`) the
  backgrounded process writes on the instance itself — there is no external
  scheduler to poll, unlike Slurm.

## Behavioral difference from HPC, worth knowing

On Explorer (Slurm), an over-quota job is **accepted** and then sits
pending forever — "submitted OK" is not a success signal there. On AWS,
an over-quota or otherwise unsatisfiable request **fails immediately** at
`submit()`, with a clear error naming the quota problem. If you see an
error right at submit time rather than a silent pend, that's expected
behavior here, not a bug.

## Known blocker: organization-level EC2 deny

As of this writing, every AWS action on a **Free Plan** (no-card,
$100-credit) account fails with:

```
An error occurred (UnauthorizedOperation) when calling the
DescribeAvailabilityZones operation: You are not authorized to perform
this operation ... with an explicit deny in a service control policy:
arn:aws:organizations::<org-id>:policy/.../service_control_policy/<policy-id>
```

This is **not a quota or IAM permissions problem**. It was confirmed by
reproducing the identical error both before and after a GPU quota increase
was formally approved on the same account — ruling out quota as the cause.
It is an AWS Organizations **Service Control Policy** applied to this free
account type, which explicitly denies EC2 actions account-wide as an
anti-abuse measure. This cannot be fixed by the IAM user; it requires
either a standard (card-on-file) AWS account, or an account provisioned
outside this restricted organization (e.g. an allocation from an industry
partner).

**If you hit this error:** don't spend time debugging IAM policies or
quota — check which account type you signed up with first.

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| `UnauthorizedOperation ... explicit deny in a service control policy` | Free Plan account restriction — see above. Needs a different account type. |
| `VcpuLimitExceeded` / `InstanceLimitExceeded` at submit | GPU quota not yet approved, or approved in the wrong region. Quotas are per-region. |
| `.pem not found` | Check `key_path`/`pem` in config matches where you actually moved the downloaded key. |
| SSH never comes up after instance reaches "running" | Security group may not allow inbound 22 from your current IP (it changes if you switch networks) — resubmitting re-authorizes it automatically. |
| `boto3 is not installed` | Run `pip3 install boto3`. |

## Authors

Connector design: Venkat Neelraj Nitta (HPC runner), Kinshuk Singh (RunPod
runner), Vishak Shashikumar (RunPod runbook). AWS runner implementation and
this runbook: Srushti Patil.
