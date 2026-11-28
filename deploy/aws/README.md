# EchinoAI on AWS

The Raspberry Pi stays the EchinoAI server. AWS adds three things, all in **Mumbai (ap-south-1)** so patient data stays in India:

> **Our setup (DATANYX'26):** the hackathon's AWS account only allows **Sydney (ap-southeast-2)**; Mumbai is blocked by the organisation's policy. So we run everything with `AWS_REGION=ap-southeast-2`, bucket `echinoai-cases-000755993955`. For a real Indian hospital use an account that allows ap-south-1.

| AWS service | What it holds | Made by |
|---|---|---|
| **DynamoDB** table `echinoai-signoffs` | the sign-off database: one item per doctor sign-off (stage, decision, reason, clinician, model version, links to the files) | `setup_aws.sh` |
| **S3** bucket `echinoai-cases-<account-id>` | the patient-data store: for each signed-off case the de-identified report text, the CT / ultrasound / MRI scan, and the VEYRA report PDF the patient brought; plus nightly Pi backups | `setup_aws.sh` |
| **S3 + CloudFront** `echinoai-site-<account-id>` | the EchinoAI website on a `https://xxxx.cloudfront.net` link; `/api/*` is passed through to the Pi | `site_aws.sh` |

VEYRA is a separate product with its own website script in the VEYRA repo (`deploy/aws/publish_veyra_site.sh`). The two share no bucket, no table and no key. The only link between them is the patient: they download the PDF report from their VEYRA wearable and hand it to the doctor, who uploads it into EchinoAI with the CT scan. That PDF then lives in EchinoAI's S3 bucket with the case.

```
doctor (website / phone app)
     │  report + CT scan + VEYRA PDF
     ▼
Raspberry Pi  ── EchinoAI API ── stage, sign-off, local audit log (works offline)
     │  after sign-off, in the background (queue in logs/aws_outbox/, retries when offline)
     ├──▶ S3        cases/<site>/<yyyy>/<mm>/<dd>/<case_id>/report.txt, scan.png, veyra_report.pdf, case.json
     └──▶ DynamoDB  site = pi-1, case_id = 20261129T021300Z-1a2b3c4d, stage, decision, files...
```

## Step by step

### Step 1. AWS account (5 min, once)
1. Sign up at aws.amazon.com (a card is needed; everything here fits the free tier for a hackathon).
2. Sign in to the console. Top right, set the region to **Asia Pacific (Mumbai) ap-south-1**.
3. Optional but good: Billing > Budgets > create a monthly budget of $5 with an email alert.

### Step 2. Create the database, the bucket and the Pi's key (2 min, once)
1. In the console top bar, click the **CloudShell** icon (`>_`). A terminal opens, already logged in.
2. Upload `deploy/aws/setup_aws.sh` (CloudShell: Actions > Upload file) and run:
   ```bash
   bash setup_aws.sh
   ```
3. It prints four values: **bucket**, **access key ID**, **secret access key**, **region**. Copy them now; the secret is shown only once. Then `rm ~/echinoai-pi.env` in CloudShell.

What it made: a private, encrypted, versioned bucket that refuses plain HTTP; a pay-per-request DynamoDB table with point-in-time recovery and deletion protection; and an IAM user `echinoai-pi` that can only put/get files in that bucket and put/query that table. It cannot delete anything or see anything else in the account.

### Step 3. Turn AWS on for the Pi (2 min)
On the Pi, in the EchinoAI folder (after `git pull`):
```bash
bash deploy/aws/pi_enable_aws.sh
```
Paste the bucket, access key ID and secret when asked (the secret is hidden while you type). The script saves them in `/etc/echinoai/aws.env` (only your user can read it), installs `boto3`, restarts the EchinoAI service and runs a test. You should see `"table_status": "ACTIVE"`.

### Step 4. Check that cases arrive
1. Open the website, analyse a report, upload a CT scan and (optional) the VEYRA PDF, then press **Save** in "Your decision".
2. The message says `Case 2026...-xxxx (report, scan, VEYRA PDF) queued for the AWS case store.`
3. On the Pi:
   ```bash
   curl localhost:8000/api/cloud              # pending: 0 = everything uploaded
   curl localhost:8000/api/cloud/signoffs     # latest sign-offs, read back from DynamoDB
   ```
4. In the console: **DynamoDB > Tables > echinoai-signoffs > Explore items**, and **S3 > echinoai-cases-... > cases/**.

### Step 5. EchinoAI website on AWS (optional, 10 min)
In CloudShell (or Git Bash with the AWS CLI on the laptop), from the EchinoAI repo folder with `web/dist` built:
```bash
git clone https://github.com/Ray-5106/EchinoAI.git && cd EchinoAI && git checkout web   # private repo: password = GitHub token
bash deploy/aws/site_aws.sh
```
It prints `https://xxxx.cloudfront.net`. Wait 5-10 minutes the first time. After a website change: `cd web && npm run build`, then run the script again. If the Pi's Tailscale link changes, run it with `API_ORIGIN=new-name.ts.net` (for an existing site, edit the `pi-api` origin in CloudFront > Distributions > Origins).

## Everyday use

| Want to | Do |
|---|---|
| See if uploads are working | `curl localhost:8000/api/cloud` (`last_error`, `pending`) |
| Upload the queue now | `curl -X POST localhost:8000/api/cloud/sync` |
| Keep one case on the Pi only | send `"share_case": false` with the sign-off |
| Stop sending VEYRA PDFs | `ECHINOAI_S3_SEND_PDF=0` in `/etc/echinoai/aws.env`, then `sudo systemctl restart echinoai-api` |
| Turn AWS off | `bash deploy/aws/pi_enable_aws.sh --off` |
| Download a case file | S3 console > the file > Download (or `cloud.file_link(key)` for a 10-minute link) |
| Restore a Pi | download the newest `backups/pi-1/echinoai_*.tar.gz` from S3 and untar it in `~/EchinoAI` |
| Test without an AWS account | `pip install boto3 "moto[s3,dynamodb]" && python tools/test_aws.py` |

## What is uploaded, and what is not

- **Report text**: after the same pattern-based de-identification the learning memory uses (names after Name:/Patient:, honorifics, UHID/MRN/IP numbers, dates, phone numbers). It is not perfect, so do not type real names.
- **Scan**: rebuilt from the pixels only, so DICOM tags, EXIF and the file name are gone. Names burned into the image itself stay.
- **VEYRA PDF**: uploaded as it is, and it shows the wearer's name as they typed it on the wearable. Turn off with `ECHINOAI_S3_SEND_PDF=0`.
- **DynamoDB item**: clinician name or ID, stage, decision, reason, size, model version, the first 300 characters of the de-identified report, file links. No image data.
- Nothing is uploaded until a doctor signs off. Analyses that are never signed off stay on the Pi.

For real patients (not the hackathon's synthetic and public data), get patient consent and the hospital's approval first; India's DPDP Act 2023 applies to health data.

## Cost (ap-south-1, hackathon scale)
DynamoDB pay-per-request and S3 storage for a few hundred cases are well under $1/month and mostly inside the free tier. CloudFront's free tier covers 1 TB/month. Point-in-time recovery adds a few cents per GB.

## If something fails
| Message | Fix |
|---|---|
| `SignatureDoesNotMatch` / `RequestTimeTooSkewed` | the Pi's clock is wrong: `timedatectl` should say synchronized; check the Wi-Fi |
| `AccessDenied` | wrong key or bucket name in `/etc/echinoai/aws.env`, or the key was deleted in IAM |
| `ResourceNotFoundException` | the table is in another region: `AWS_REGION` must be `ap-south-1` |
| `boto3 is not installed` | `~/EchinoAI/.venv/bin/pip install boto3`, restart the service |
| CloudFront: "Your account must be verified" | new AWS accounts sometimes need a support case before the first CloudFront distribution; the database and bucket work without it |
| Website loads but analyses fail | the Pi is off or its Tailscale Funnel is down: `curl https://echinoai.taild2872f.ts.net/api/health` |
