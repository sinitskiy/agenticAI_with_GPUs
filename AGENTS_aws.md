**Status: working.** The connector's AWS runner (`compute/runners/aws.py`) has run a live job on a
g4dn.xlarge (one NVIDIA T4, about 15 GB of GPU memory). It implements the same six-method `Runner`
interface as the HPC backend and auto-discovers the GPU AMI, default VPC/subnet and security group
at submit time, so config only needs `region`, `instance_type`, `key_name`, `pem`, `profile`.

What the account needs:

- The Paid Plan. On the Free Plan every EC2 call fails with an explicit deny from a service control
  policy, and no quota increase clears it.
- GPU quota for "Running On-Demand G and VT instances", in the same region as the key pair. One
  g4dn.xlarge uses 4 vCPUs.

Facts for any run:

- The GPU is whatever `instance_type` in the config says (a T4 for g4dn.xlarge). Report the GPU type
  with every number.
- `submit` starts a billed instance, and it is not stopped when the job ends. Only `cancel`
  terminates it. Cancel when you are done, and check that none is left running before you report.