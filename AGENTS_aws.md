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

## Rules that worked in three real T4 launches

These came from running a real job three times. Adjust them to your own setup.

- Ask the person before every `submit`, `cancel` and `ssh`, and wait for a yes
  that names the command. Keep one instance at a time. Check none is running
  before `submit` and after `cancel`.
- Before `submit`, show the person the render time, the latest allowed start,
  the deadline, the planned end and the exact script path. A render that sits
  too long goes stale. Render again if it does.
- After `submit`, read the job log for the line that says the safety stop is
  armed (see Part 9 of the manual). If it is missing, ask the person for a
  `cancel`.
- Poll with `watch`, `logs` and `fetch` on the one approved instance, with at
  least 10 minutes between polls. In our runs `status` did not work on AWS.
  `watch` can end up to one interval after its `--timeout`.
- On Windows, put `PYTHONUTF8=1` in front of `connector.py logs`.
- Copy results off every hour with `fetch`, and once more at least 20 minutes
  before the safety stop. A stopped instance has no address, so `fetch` cannot
  reach it. Always fetch before `cancel`, because `cancel` deletes the disk.
- Never print key paths, login names, config contents or `~/.aws`. Mask any
  `/home/<name>` path as `/home/<instance-user>` before you show a log.
- Stop after three failed commands in a row and tell the person.
- Report the GPU type with every number. If the safety stop fired before the
  `cancel`, report both GPU-hour figures: launch to the stop, and the
  connector's ledger figure.
- Test your code against the real files from the first real run, with their
  real relative paths, and run tests from a folder outside any git repository.
