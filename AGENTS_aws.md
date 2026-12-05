# GPU execution on AWS

**Status: implemented, blocked on account access.** The connector's AWS
runner (`compute/runners/aws.py`) is fully implemented against the same
six-method `Runner` interface as the working HPC backend — it auto-discovers
the GPU AMI, default VPC/subnet, and security group at submit time, so
config only needs `region`, `instance_type`, `key_name`, `pem`, `profile`.

It has not completed a live run. Every attempt fails with an
organization-level Service Control Policy explicit-deny on EC2, specific to
"Free Plan" (no-card) AWS accounts — confirmed independent of GPU quota
(the identical error occurred both before and after a quota increase was
approved). This is not fixable by the end user; it needs a standard
(card-on-file) account or an account from outside this restricted
organization.

See `step-by-step-manual-aws.md` and `compute/RUNBOOK_aws.md` for full setup
instructions and the complete troubleshooting record.
