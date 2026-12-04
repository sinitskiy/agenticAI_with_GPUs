# Running agentic AI on AWS: step by step

Follow these steps in order. You do not need any AWS background.

**Status:** this path is currently **blocked at the account level** for
standard student/free-tier AWS accounts (see "Known blocker" below). The
steps below document everything that was set up and verified, up to that
block, so the next person doesn't have to rediscover any of it.

**What you start with:** a laptop and an AWS account.
**What you end with (once unblocked):** a running GPU instance reachable by
the connector, same as the HPC/Explorer path.
**Time:** roughly 30-45 minutes of one-time setup, assuming no blockers.

## Before you start

You need three things:
1. An AWS account.
2. `git`, `python3`, and the AWS CLI installed locally.
3. `boto3` installed: `pip3 install boto3`.

## Part 1: Create the account

Go to aws.amazon.com and sign up. Two account paths exist:
- **"Free Plan" (no card required, $100 credit, ~182-day trial)** — the path
  tested here. **This path hit a hard organizational block on EC2** (see
  "Known blocker").
- **Standard account (requires a payment card)** — not yet tested, but
  likely necessary to get past the block below. If you're setting this up
  for the first time, start here instead to save time.

## Part 2: Request the GPU quota increase (submit this first — it's slow)

1. Console → **Service Quotas** → **AWS services** → search **EC2**.
2. Search the quota list for **"Running On-Demand G and VT instances"**.
3. Click **"Request increase at account level"**, enter **4**, submit.
4. This can take hours to a few days to approve. Move on to the rest of
   setup while it's pending — don't block on it.

## Part 3: Create an IAM user (don't use the root account day to day)

1. IAM → Users → **Create user**. Name it, e.g. `yourname-cli`. Leave
   console access unchecked (you only need programmatic access).
2. Attach the policy **`AmazonEC2FullAccess`**.
3. Open the new user → **Security credentials** tab → **Access keys** →
   **Create access key** → choose **"Command Line Interface (CLI)"**.
4. **Copy both the Access Key ID and Secret Access Key immediately** — the
   secret is shown only once.
5. **Do not paste these into a shared document, terminal recording, or
   screenshot that leaves your machine.** If this happens accidentally,
   deactivate and delete that key immediately in IAM and generate a new one.
6. Locally, run:
   ```
   aws configure --profile <your-profile-name>
   ```
   and paste in the Access Key ID, Secret Access Key, region (`us-east-1`),
   and leave output format blank.
7. Verify it worked:
   ```
   aws sts get-caller-identity --profile <your-profile-name>
   ```
   This should print your account ID and user ARN.

## Part 4: Create the key pair

1. EC2 → **Key Pairs** → **Create key pair**. Name it, type **RSA**, format
   **.pem**.
2. It downloads automatically. Move and lock it down:
   ```
   mkdir -p ~/.ssh
   mv ~/Downloads/<your-key>.pem ~/.ssh/
   chmod 600 ~/.ssh/<your-key>.pem
   ```

## Part 5: Clone the repo and configure the connector

1. ```
   git clone https://github.com/sinitskiy/agenticAI_with_GPUs.git
   cd agenticAI_with_GPUs/compute
   ```
2. Create `connector_config.json` (this file is gitignored — never commit
   it) with the `aws` block under `runners`:
   ```json
   {
     "default": "hpc",
     "runners": {
       "aws": {
         "region": "us-east-1",
         "instance_type": "g4dn.xlarge",
         "key_name": "<your key pair name>",
         "pem": "~/.ssh/<your-key>.pem",
         "profile": "<your-profile-name>"
       }
     }
   }
   ```
   Note: unlike earlier drafts of this setup, the current connector
   auto-discovers the AMI, VPC/subnet, and security group at submit time —
   you do not need to supply them.

## Part 6: Run the check

```
python3 connector.py --runner aws check
```

If this succeeds, continue to the same `submit` / `watch` / `logs` / `fetch`
/ `cancel` cycle documented in `step-by-step-manual-external-gpus.md`,
substituting `--runner aws` for `--runner hpc`.

**Always run `cancel` the moment you're done with an instance.** Unlike
Explorer, nothing here is free — an instance left running keeps billing
per hour until terminated.

## Known blocker (as of this writing)

On a **Free Plan** (no-card, $100-credit) AWS account, `check` and every
other AWS action fail with:

```
UnauthorizedOperation: ... explicit deny in a service control policy
```

This is an **organization-level Service Control Policy** applied to this
account type, blocking EC2 entirely — independent of IAM permissions and
independent of GPU quota (confirmed: the error persists identically even
after a GPU quota increase was approved). This is not fixable by the
end user; it requires either a standard (card-on-file) AWS account, or an
account provisioned outside this restricted organization (e.g. via an
industry partner allocation).

## Security note

Access keys are sensitive credentials. Never commit `connector_config.json`,
never paste a Secret Access Key into a chat log, screen recording, or
document that leaves your machine. If a key is ever exposed, deactivate and
delete it in IAM immediately and generate a replacement.
