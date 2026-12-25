# Running agentic AI on AWS: step by step

This manual gets you from "no AWS account" to a working connector check, and
then to a first GPU run. It follows the same pattern as the Explorer manual.

**Status (tested Dec 15 to 17, 2026, on Windows with Git Bash):** account
upgrade, quota request, key pair, login, config, `check`, and a real test job on
a `g4dn.xlarge` GPU (launch, output, cancel) all work. See Part 7.

## Before you start

You need:
1. A payment card. The Paid Plan needs a card on file. A small test costs
   only cents, and the $100 credit and your spend limit are a backstop.
2. `git`, `python` (or `python3`), `pip` and the AWS CLI installed locally.
3. `boto3` installed: `pip install boto3`.

To install the AWS CLI on Windows, download and run
`https://awscli.amazonaws.com/AWSCLIV2.msi`, then **close Git Bash and open a
new window**. The old window will not see the new program. Check it with:

```
aws --version
```

## Part 1: Create the account and leave the Free Plan

Go to aws.amazon.com and sign up. Signup puts the account on the **Free Plan**
without asking. The Free Plan blocks GPU instances (see "Known blocker" at the
end), so upgrade right away:

1. On Console Home, find the **Cost and usage** box. Click **Upgrade plan**.
2. Set a monthly spend limit. The minimum is $20. When you reach the limit the
   project is paused, so this works as a hard cap, not just a warning.
3. Finish the remaining steps. Our credits were still there afterwards (see below).

Things to know about the account setup:

- We clicked **Activate advanced features** on the Projects page. Our setup then
  had three accounts in one organization: a management account (something like
  `<your-name>-Team Management`), an extra `Identity Delegated Admin` account, and
  the project account called **New Project**. We did not test whether activation
  is needed, or whether the extra accounts come from it. **Do all the work below
  in New Project.** Check the account ID in the top-right menu.
- Billing and credits live in the management account. Ours showed a $100 AWS
  Free Tier credit and a $20 budget credit, both valid until Dec 15, 2027, under
  Billing and Cost Management, then Credits. The project account shows $0 there.
  Estimates update about once a day.
- Your project has a default region. Ours was **Ohio (us-east-2)**. Use that
  one region for everything: the quota, the key pair and the config. Look at
  the region dropdown in the top right of the console. It can show a different
  region than the one you need.

## Part 2: Request the GPU quota increase (do this first, it is slow)

1. Make sure the console region is your project region (the dropdown in the
   top right).
2. Open **Service Quotas**, then **AWS services**, then search for **EC2**.
3. In the quota list, search for **G and VT**. Open **Running On-Demand G and
   VT instances**. Do not pick the rows that say "Spot".
4. The value starts at **0**. The Paid Plan upgrade does not change it.
5. Click **Request increase at account level**, enter **4**, and submit.
   A `g4dn.xlarge` uses 4 vCPUs, so 4 is exactly one instance. (Two instances
   need 8. Running instances count against the quota.)
   We tested with a quota of 8 (AWS granted 8 after an appeal that asked for
   4). A quota of 4 should allow one instance at a time, because one
   g4dn.xlarge uses 4 vCPUs, but we have not tested that.
6. Under **Quota request history** the request shows as **Pending**. Within
   about an hour it turned into an AWS support case, and the first email only
   said they were working on it. Replies come by email. Do not reply to that
   email address. Use the link inside the email to open the case.
7. This can take hours or days. Do not wait. Move on to Part 3.
8. The first request can be denied with a generic message ("we are unable to
   approve your service quota increase request"). Ours was. Do not give up:
   open the case in the Support Center (the link is in the email), reply with
   a detailed use case, and ask for 4 vCPUs. Say what you run (one
   `g4dn.xlarge`, a few GPU-hours), that you will terminate it after each job,
   and what your spend limit is. After we did this, AWS approved the request
   within about a day. Approval is not guaranteed.

The quota is per region. A request in the wrong region will not help you.

## Part 3: Create an IAM user for the command line

Do not use the root account for day-to-day work.

Do not try `aws configure sso` on this account setup. The browser login
succeeds, but the terminal then says `No AWS accounts are available to you`.
Use an IAM user with access keys instead.

In the console, in the project account:

1. Open **IAM**, then **Users**, then **Create user**.
2. Name it `capstone-cli`. Leave console access unticked.
3. Choose **Attach policies directly**. Tick **AmazonEC2FullAccess** and
   **AmazonSSMReadOnlyAccess**. The runner uses EC2 and SSM. If a launch later
   fails with a permission error, the error will name the missing action. Add
   that policy.
4. Create the user. Open it, go to **Security credentials**, and click
   **Create access key**. Choose **Command Line Interface (CLI)**.
5. Copy the **access key ID** and the **secret access key**. The secret is
   shown only once.

Then on your computer:

```
aws configure --profile capstone
```

Enter the key ID, the secret, your project region (for example `us-east-2`),
and press Enter for the output format. If it asks about configuring AWS skills
or the MCP server for coding agents, answer `n`. We do not need it.

Test the login:

```
aws sts get-caller-identity --profile capstone
```

The `Account` in the answer must be your project account.

## Part 4: Create the key pair

1. In the console, in your project region, open **EC2**, then **Key Pairs**
   (under Network & Security), then **Create key pair**.
2. Name it `capstone-key`. Choose **RSA** and **.pem**. Click **Create key
   pair**.
3. The `.pem` file downloads **once**, right when you click. You cannot
   download it again. If you lose it, delete the key pair and make a new one.
4. Move it somewhere permanent and lock it.

On Mac or Linux:

```
mkdir -p ~/.ssh
mv ~/Downloads/capstone-key.pem ~/.ssh/
chmod 600 ~/.ssh/capstone-key.pem
```

On Windows with Git Bash, `chmod 600` does nothing (the file still shows
`-rw-r--r--`). Lock it with Windows permissions instead:

```
mkdir -p ~/.ssh
mv ~/Downloads/capstone-key.pem ~/.ssh/
icacls "$(cygpath -w ~/.ssh/capstone-key.pem)" /inheritance:r /grant:r "$USERNAME:R"
```

Check it. It should list only your own user with `(R)`:

```
icacls "$(cygpath -w ~/.ssh/capstone-key.pem)"
```

The key pair is per region. A key made in a different region will not work.

## Part 5: Clone the repo and configure the connector

```
git clone https://github.com/sinitskiy/agenticAI_with_GPUs.git
cd agenticAI_with_GPUs
cp compute/connector_config.example.json compute/connector_config.json
```

Open `compute/connector_config.json` and edit the **aws** section only:

- `region`: your project region, for example `us-east-2`
- `instance_type`: `g4dn.xlarge` (one T4 GPU, the cheaper choice for a smoke
  test, instead of the larger default in the example file)
- `key_name`: `capstone-key`
- `pem`: `~/.ssh/capstone-key.pem`
- `profile`: `capstone`

Check that git ignores your config file. This must print a rule, not nothing:

```
git check-ignore -v compute/connector_config.json
```

The file holds your profile name and key path. Never commit it.

## Part 6: Run the check

```
cd compute
python connector.py --runner aws check
```

The `--runner aws` option goes **before** the subcommand. Putting it after
`check` gives `unrecognized arguments`.

It prints the config, the runner, and your profile, region and instance type.
It ends with `OK`. The check does not launch anything and costs nothing. It
tests your key file, `ssh`, your credentials, and one read-only call to AWS.

If this succeeds, continue to the same `submit` / `watch` / `logs` / `fetch`
/ `cancel` cycle documented in `step-by-step-manual-external-gpus.md`,
substituting `--runner aws` for `--runner hpc`. You can only launch once the
GPU quota from Part 2 is approved. Until then a launch fails with a quota
error. Part 7 shows a small first test.

For a first run, keep it small: one target, one `g4dn.xlarge`, a few GPU-hours.

**Always run `cancel` the moment you are done with an instance.** Unlike
Explorer, nothing here is free. An instance left running keeps billing per
hour until it is terminated.

## Part 7: Run a small test job

Write a tiny script, for example `smoke_test.sh`:

```
#!/bin/bash
echo "hello from $(hostname)"
nvidia-smi || echo "no nvidia driver on this image"
sleep 30
echo "done"
```

Run these **one at a time**. Wait for each to finish before the next. Paste
only the command, never the terminal's own output. Git Bash runs old lines too,
and that started two instances by accident in our first try.

1. Check nothing is already running:

```
aws ec2 describe-instances --profile capstone --region <your-region> \
  --query "Reservations[].Instances[].[InstanceId,State.Name]" --output text
```

2. Launch once:

```
python connector.py --runner aws submit smoke_test.sh --label smoke-test --new-run
```

This takes one to three minutes. It prints an instance ID that starts with
`i-`. Do not press Ctrl+C and do not run it twice. Each run starts a new
instance, and the meter starts as soon as it launches.

3. After about 40 seconds, read the output:

```
python connector.py --runner aws logs i-YOURID
```

You should see the hostname, a Tesla T4 in the `nvidia-smi` table, and `done`.
The default image already has the NVIDIA driver.

4. Stop the meter:

```
python connector.py --runner aws cancel i-YOURID
```

`submit` does not shut the instance down when the job ends. Only `cancel` does.

5. Run the check from step 1 again. The instance should say `shutting-down`,
then `terminated` after a few minutes. Billing stops once it says
`shutting-down`. If one stays on `shutting-down` for a long time, use **EC2,
Instances, Instance state, Force terminate** in the console.

Our test ran for about two and a half minutes. We estimate it cost cents, but Billing had not posted the EC2 charge when we checked.

If a launch fails with `VcpuLimitExceeded`, the instances already running use
up your quota. Terminate the old ones first, or ask for a higher quota.

## Part 8: What a real job on a T4 taught us

We ran a real search job (a protein-design pipeline) three times on a
`g4dn.xlarge` (one NVIDIA T4, about 15 GB of GPU memory). The first two runs
stopped at bugs in our own job script. The third ran for 2.7 hours. This part
lists what we learned so you do not repeat it. The numbers come from one
machine type and one job. Treat them as examples, not guarantees.

### What a run looked like

| Step | What we saw |
|---|---|
| Install of the Python environment | about 73 seconds |
| GPU check (the repo's smoke test on the T4) | about 33 seconds, `Tesla T4`, 14912 MiB |
| Downloads | two model checkpoints (2.9 GB and 4.1 GB) and the AlphaFold2 parameters (5.6 GB), about 12.6 GB in total |
| Free space on the root disk at the start | about 50 GB |

The checkpoints were checked against the size and sha256 that the Hugging Face
API publishes. The `uv` installer and the Foldseek download were not pinned or
checksummed. That is a known risk. If you copy this setup, pin both.

### How much GPU memory and time it used

- Best-of-n search at `max_batch_size` 4 fit on the T4. Three slices of 8
  designs peaked at 8229, 9949 and 10507 MiB of 15360 MiB. They took 11 to 23
  minutes each, which is about 28 designs per T4 GPU-hour.
- A beam-search slice at the repository defaults peaked at 12275 MiB and had
  not finished after 81 minutes. Plan for it to be much slower and heavier than
  best-of-n.
- The instance ran for 2.7 hours but the three slices were only 0.86 GPU-hours
  of that. The rest was setup, the beam-search slice and waiting. Budget for
  the whole instance lifetime, not only the slices.

### On a Windows laptop

- Put `PYTHONUTF8=1` in front of `connector.py logs`. A check mark in the job
  log can crash the command with `UnicodeEncodeError ... charmap` when the
  output is piped. Example: `PYTHONUTF8=1 python connector.py logs i-YOURID`.
- Do not run a script that imports files from its own folder with
  `python -I`. The import fails.
- Files you send to the instance must have Unix (LF) line endings. Windows
  tools can write CRLF. Check with `grep -c $'\r' yourfile`. It should print 0.

### The connector on AWS

- In our runs `connector.py status` did not work on AWS. Use `watch`, `logs`
  and `fetch`.
- `watch` can end later than `--timeout`. It sleeps a whole `--interval`
  before it checks the time. With `--interval 600 --timeout 1620` ours ended
  after 1800 seconds.
- `logs --tail 60` misses the start of the log, where the startup lines are.
  Use a larger `--tail`, or `fetch` and read the file.
- Every `submit`, `cancel` and `ssh` should need a yes from a person. In Claude
  Code you can set this with `ask` rules in `/permissions`.

### Test against real output, not against your own examples

Both launch failures passed every local test.

1. A git check ran from a folder that was not inside the repository. Our tests
   ran inside a repository, so they never saw it. Run your tests from a folder
   outside any git repository.
2. The results file listed design files with paths relative to the repository
   folder. Our code looked for them relative to the login folder. Our tests
   used example files we had written ourselves, with absolute paths.

After your first real run, copy the real output files into your tests, keep
their real relative paths, and rebuild the test data from them.

## Part 9: Get your results off before the machine stops

A long job needs a safety stop, and a stopped machine cannot be read. This part
explains both, and the order to do things in.

### The safety stop (dead-man switch)

`submit` starts a billed instance and nothing stops it when the job ends. If
you forget it, the meter keeps running. So our job script schedules a shutdown
as its first step, for the session deadline plus a few seconds. The job log
printed the proof:

```
Shutdown scheduled for <date and time> UTC, use 'shutdown -c' to cancel.
dead-man switch ARMED: ... MODE=poweroff ...
```

Read these two lines in the log soon after every launch. If they are missing,
cancel the instance. This line is written by the script itself on the
instance, so it is not independent proof that the stop will fire. We watched
it fire once (below).

### What the halt does

In our third run the halt fired on schedule. In the EC2 console the instance
showed:

- **Instance state: Stopped.** It was not terminated.
- **Public IPv4 address and DNS: empty.**

A stopped instance has no public address, so the connector cannot reach it:

```
python connector.py fetch i-YOURID
...
nothing found for i-YOURID        (exit code 1, no files copied)
```

So **anything you did not copy off before the halt is stuck on the stopped
disk.** You cannot fetch it. The disk stays and keeps billing until you run
`cancel`. AWS does not charge compute for a stopped instance, but it does
charge for its disk. Check your bill to confirm.

### What `fetch` copies

`fetch` copies the job's `outputs/` folder plus `job.log` and `job.exit`. It
does not copy the rest of the disk. Write everything you want to keep into
`outputs/`. Our third run's fetch was 210 files and 24.8 MB.

### The order to do things in

1. **Fetch every hour.** One `fetch` of the running instance is cheap.
2. **Fetch once more at least 20 minutes before the halt.** Not at the last
   minute.
3. **Check the copy is complete:** the file count and size look right, and the
   status file shows how the job ended.
4. **Then run `cancel`.** It deletes the disk, so there is no undo.
5. **Check the console.** The instance should say `terminated`. Open EC2,
   Elastic Block Store, Volumes in the same region. It should list no volume.
6. **Check nothing else is running.** Terminated instances stay in the list
   for about an hour.

### Someone must be at the keyboard

Our plan was a timed fetch at 9:44 PM, three minutes before the halt. It
started at 9:51 PM, after the halt, because the approval prompt for the
command sat waiting until a person pressed yes. A timer cannot beat an
approval prompt. If every `fetch` needs a yes, plan the last one early, with a
person present.

### What to collect before the halt

For each run, copy these into `outputs/` so a fetch gets them:

- the status file and the final outcome of the job,
- the results tables and the event or cost records,
- the GPU check (the GPU type and memory) and a list of installed packages,
- GPU memory samples taken during the job (we sampled every 2 seconds),
- one real output structure, so you can check chain names and file formats.

A reviewer who was not there should be able to see from these files that
something meaningful ran on that machine.

### Two numbers for the cost

The connector's ledger counts an instance's lifetime from launch to the
`cancel` record. If the halt stopped the instance first, the ledger also
counts the stopped time, so it overstates the time the GPU was running. We
report both: launch to the halt, and the ledger figure. For our third run they
were 2.71 and 3.02 T4 GPU-hours. Compute follows the first figure. The disk
follows the second.

### How to arm the safety stop

This is the code our job script ran first, before any install or download. It
worked on all three of our launches on the default image. Fill in the three
values on your laptop before you send the script. Compute the deadline as a
Unix time and also as text.

```
say() { echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] job.sh: $*"; }

DEADLINE_EPOCH=1700000000            # Unix time when the machine must stop
DEADLINE_UTC="2026-01-01T00:00:00Z"  # the same time as text, for the log
MIN_REMAINING_MIN=30                 # the fewest minutes your session needs

now=$(date +%s)
say "instance clock epoch=$now; deadline epoch=$DEADLINE_EPOCH ($DEADLINE_UTC); remaining $(( (DEADLINE_EPOCH - now) / 60 )) min"

# 1. Passwordless sudo is required. If it is missing, start nothing.
if ! sudo -n true 2>/dev/null; then
    say "FATAL: no passwordless sudo, so the dead-man switch cannot be armed. Nothing was started. CANCEL THIS INSTANCE."
    exit 3
fi

# 2. A script that waited too long before it was sent halts at once.
if [ "$now" -ge "$DEADLINE_EPOCH" ]; then
    say "the deadline has already passed (stale render): halting now"
    sudo -n shutdown -h now
    exit 4
fi
remaining_min=$(( (DEADLINE_EPOCH - now + 59) / 60 ))
if [ "$remaining_min" -lt "$MIN_REMAINING_MIN" ]; then
    say "only $remaining_min min remain, fewer than the $MIN_REMAINING_MIN min this session needs: halting now"
    sudo -n shutdown -h now
    exit 4
fi

# 3. Schedule the stop, then prove it is scheduled.
sudo -n shutdown -h +"$remaining_min" "dead-man switch: session deadline $DEADLINE_UTC"
sleep 2
if [ -s /run/systemd/shutdown/scheduled ]; then
    say "dead-man switch ARMED: $(tr '\n' ' ' < /run/systemd/shutdown/scheduled)"
else
    # 4. Fallback: a systemd timer. If that fails too, halt rather than run unguarded.
    say "shutdown -h +N is not visible in /run/systemd/shutdown/scheduled; arming a systemd timer as well"
    sudo -n systemd-run --unit=deadman-halt --on-active="$(( DEADLINE_EPOCH - $(date +%s) ))s" /usr/sbin/shutdown -h now
    if systemctl list-timers --all 2>/dev/null | grep -q deadman-halt; then
        say "dead-man switch ARMED by systemd timer deadman-halt"
    else
        say "FATAL: could not arm any dead-man switch: halting now instead of running unguarded"
        sudo -n shutdown -h now
        exit 3
    fi
fi
```

What to know:

- **Run it first.** Put it before the install and the downloads, so a failed
  install cannot leave the machine unguarded.
- **Look for the proof.** Within a few minutes of every launch, read the job
  log. You want a line starting `dead-man switch ARMED`. It prints the time of
  the scheduled stop. If you see `FATAL`, or no `ARMED` line, cancel the
  instance.
- **The stop is a little late.** `shutdown` works in whole minutes, so ours was
  scheduled 15 to 49 seconds after the deadline.
- **What we saw fire.** In our third run the stop fired and the instance ended
  **Stopped**, as described above.
- **What we did not see.** The stale-script halts (step 2) and the systemd
  fallback (step 4) never ran in our launches. Treat them as untested.
- **To cancel a scheduled stop** from the instance, run `sudo shutdown -c`. Do
  not do this unless you mean to extend the session. Then arm a new one.
- **This protects your bill, not your data.** A stopped machine cannot be read.
  Fetch first (see above).

## Part 10: Before you launch on an 8-GPU A100 instance (not yet tested)

**Status: written from our T4 experience. Nobody has run this job on an 8-GPU
instance yet.** Treat every step here as a plan to check, not as something
that is known to work.

### What changes compared with the T4

- The smallest A100 instance AWS sells has 8 A100 GPUs and 96 vCPUs. There is
  no one-GPU version.
- It costs about 22 dollars an hour on demand. The meter runs from launch to
  termination, whether or not the GPUs are busy. The environment install and the
  downloads count too.
- 100 dollars of credit covers about 4.5 hours of wall clock.
- A test that fails on a T4 costs cents. The same bug on this instance costs
  about 22 dollars an hour. Our first two launches failed on T4s and cost about
  50 cents together at the on-demand price we assumed. Run the same job script
  on a T4 first, for at least the install, the GPU check and one slice.

### Before you launch

1. **Quota.** Request "Running On-Demand P instances" for 96 vCPUs in the same
   region as your key pair. The quota request is slow. Do it first.
2. **Spend limit.** If your account has a low spend limit, raise it. A limit of
   20 dollars is reached in under an hour. Raising a limit costs nothing by
   itself. Set a billing alarm too.
3. **A deadline.** The plan we were given: 4 hours of wall clock, which is 32
   GPU-hours across 8 GPUs, then stop. Count the setup time inside those 4
   hours. Set the safety stop (Part 9) for launch plus 4 hours plus a few
   minutes.
4. **One instance only.** Check that nothing else is running before you
   `submit`, and again after.
5. **A person at the keyboard** for the whole session, to approve each
   `fetch` and the final `cancel`.

### The job script was written for one GPU

Our job runs one slice at a time on one GPU. We have not tried 8 at once. Our
suggestion, which is untested:

- one process per GPU, each started with `CUDA_VISIBLE_DEVICES` set to its own
  GPU number, so a process cannot see or use the others,
- the JAX setting `XLA_PYTHON_CLIENT_PREALLOCATE=false` in every process,
- GPU memory samples for each GPU, not only the first,
- a results table and a cost record per slice, saved into `outputs/` as each
  slice ends, so a late failure does not lose them.

If parallel processes interfere with each other, it is better to run fewer GPUs
and say so than to report numbers that are mixed up.

### Checklist for the first launch

1. Quota approved, spend limit raised, nothing running.
2. One `submit`, then read the first lines of the log. You want the
   `dead-man switch ARMED` line and the GPU check. The GPU check should list
   **8 A100 GPUs**. If it lists fewer, cancel.
3. Watch the install and downloads finish.
4. After the first slice ends, look at its results and cost record before
   anything else. A first slice that failed or looks wrong is a reason to
   cancel and fix, not to wait.
5. Fetch every hour. Make the last fetch at least 20 minutes before the stop.
6. Fetch first, then `cancel`.
7. In the console, check the instance says `terminated` and the Volumes page
   is empty.

### What to bring back to prove something meaningful ran

Before the instance stops, copy these into `outputs/` and fetch them:

- the GPU check (the GPU type and count),
- the status file and the final outcome of the job,
- the report file and the table of clusters against GPU-hours,
- the results table and the cost record for each finished slice,
- GPU memory samples for each GPU,
- the job log.

Report the GPU type with every number. An A100 GPU-hour is not a T4 GPU-hour.
Do not compare them.

### What the console showed (read on 24 December 2026, Ohio)

We read these in the EC2 console under Instance types. Prices change, so read
them again before you plan a budget.

| | `g4dn.xlarge` (our T4 runs) | `p4d.24xlarge` (8 A100 GPUs) |
|---|---|---|
| GPUs | 1 NVIDIA T4 | 8 NVIDIA A100, 40 GiB each |
| vCPUs | 4 | 96 |
| Memory | 16 GiB | 1152 GiB |
| On-Demand Linux price | 0.526 USD per hour | 21.95764 USD per hour |

At that price, 4 hours is about 88 dollars and 4.5 hours is about 99 dollars.
The `p4d.24xlarge` is offered in all three Ohio zones (`us-east-2a`, `us-east-2b`
and `us-east-2c`).

### Things to check on the A100 instance (not tested)

- **Where the job writes.** The `p4d.24xlarge` has 8000 GB of local SSD
  storage (8 disks), and its root volume is EBS. AWS says local instance
  storage does not survive a stop. We have not tested this. Keep everything you
  want to keep on the root volume, in the folder that `fetch` copies, and do not
  point the job at the local SSD disks.
- **The stop.** We saw the safety stop leave a `g4dn.xlarge` Stopped. Nobody has
  seen what it does on a `p4d.24xlarge`. After the stop fires, read the console.
  If it says `Terminated` and not `Stopped`, the disk is already gone.
- **Capacity.** A launch of this size can be refused for lack of capacity in one
  zone. If it is, try another zone. We have not hit this.

## Known blocker: the Free Plan

On a **Free Plan** account, `check` and every other AWS action fail with:

```
UnauthorizedOperation: ... explicit deny in a service control policy
```

This is the Free Plan itself. It is not an IAM permission problem and not a
GPU quota problem. A quota increase does **not** clear it (confirmed: the
error stayed the same after a quota increase was approved).

The fix is to upgrade to the **Paid Plan** (Part 1). After the upgrade,
`check` passes. The runner now explains this error in plain words and points
here, instead of showing the raw AWS error.

## Security note

- Your access keys live in `~/.aws/credentials` on your own computer. They are
  not in `connector_config.json` and never go in the repo.
- Never paste access keys, the secret key, or the `.pem` file into chat,
  Teams, an email or a GitHub issue.
- `compute/connector_config.json` is git-ignored. Check this with
  `git check-ignore -v` before any `git add`.
- Deleting a file from git does not remove it from history. If a key ever
  reaches a commit, treat it as leaked. Deactivate it in IAM and make a new
  one.
- When the project is over, delete the IAM access key and the key pair.
- Our job needed no AWS keys on the instance, so we put none there. The
  console showed no IAM role on our third instance. Do not copy your access
  keys onto a machine you rent.
- The console also showed `IMDSv2: Optional` with a recommendation to require
  it. We did not change it on a throwaway instance with no role. Consider
  requiring it if you attach a role.
- Two downloads in our job were not pinned or checked against a published
  checksum: the `uv` installer and the Foldseek tarball. The model checkpoints
  were checked against the published size and sha256. If you copy our setup,
  pin both once you have a checksum you verified yourself.
- Before you share a log or paste one into chat, mask the instance login name
  (for example, replace any `/home/<name>` with `/home/<instance-user>`) and
  leave out public addresses, account numbers and key names.
- A spend limit protects you only if it is set. Know yours before you launch.
  An 8-GPU A100 instance costs about 22 dollars an hour.
