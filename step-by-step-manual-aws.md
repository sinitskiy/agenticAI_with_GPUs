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