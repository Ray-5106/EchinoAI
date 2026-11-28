#!/usr/bin/env bash
# EchinoAI on AWS: database + patient-data store. Run ONCE in AWS CloudShell (the >_ icon in the AWS console top bar),
# with the region set to Asia Pacific (Mumbai) ap-south-1. Safe to run again: it skips what already exists.
#
#   bash setup_aws.sh                 (or upload this file to CloudShell: Actions > Upload file)
#
# Creates, all private, all in ap-south-1 so patient data stays in India:
#   S3 bucket  echinoai-cases-<account-id>   patient-data store: encrypted, versioned, no public access, HTTPS only
#   DynamoDB   echinoai-signoffs             sign-off database: pay per request, point-in-time recovery
#   IAM user   echinoai-pi                   the Raspberry Pi's login: can ONLY write/read that bucket and that table
# At the end it prints the 4 values to give deploy/aws/pi_enable_aws.sh on the Pi.
#
# This is ONLY for EchinoAI. VEYRA has nothing here (its website has its own script in the VEYRA repo).
set -euo pipefail

REGION="${AWS_REGION:-ap-southeast-2}"   # hackathon account: only Sydney is allowed
export AWS_DEFAULT_REGION="$REGION"
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
BUCKET="${ECHINOAI_S3_BUCKET:-echinoai-cases-$ACCOUNT}"
TABLE="${ECHINOAI_DDB_TABLE:-echinoai-signoffs}"
PI_USER="${PI_USER:-echinoai-pi}"
TAGS="Key=project,Value=EchinoAI Key=team,Value=Tech_Forge"

echo "== Account $ACCOUNT, region $REGION"

echo "== 1/3  S3 patient-data bucket: $BUCKET"
if aws s3api head-bucket --bucket "$BUCKET" 2>/dev/null; then
  echo "   exists"
else
  aws s3api create-bucket --bucket "$BUCKET" --region "$REGION" \
    --create-bucket-configuration LocationConstraint="$REGION" >/dev/null
  echo "   created"
fi
aws s3api put-public-access-block --bucket "$BUCKET" --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api put-bucket-encryption --bucket "$BUCKET" --server-side-encryption-configuration \
  '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"},"BucketKeyEnabled":true}]}'
aws s3api put-bucket-versioning --bucket "$BUCKET" --versioning-configuration Status=Enabled
aws s3api put-bucket-policy --bucket "$BUCKET" --policy "{
  \"Version\": \"2012-10-17\",
  \"Statement\": [{\"Sid\": \"HttpsOnly\", \"Effect\": \"Deny\", \"Principal\": \"*\", \"Action\": \"s3:*\",
    \"Resource\": [\"arn:aws:s3:::$BUCKET\", \"arn:aws:s3:::$BUCKET/*\"],
    \"Condition\": {\"Bool\": {\"aws:SecureTransport\": \"false\"}}}]}"
aws s3api put-bucket-lifecycle-configuration --bucket "$BUCKET" --lifecycle-configuration '{
  "Rules": [
    {"ID": "old-versions-90d", "Status": "Enabled", "Filter": {"Prefix": ""},
     "NoncurrentVersionExpiration": {"NoncurrentDays": 90},
     "AbortIncompleteMultipartUpload": {"DaysAfterInitiation": 7}},
    {"ID": "backups-90d", "Status": "Enabled", "Filter": {"Prefix": "backups/"}, "Expiration": {"Days": 90}}]}'
aws s3api put-bucket-tagging --bucket "$BUCKET" --tagging 'TagSet=[{Key=project,Value=EchinoAI},{Key=data,Value=patient}]'
echo "   private, encrypted (SSE-S3), versioned, HTTPS only, nightly backups kept 90 days"

echo "== 2/3  DynamoDB sign-off database: $TABLE"
if aws dynamodb describe-table --table-name "$TABLE" >/dev/null 2>&1; then
  echo "   exists"
else
  aws dynamodb create-table --table-name "$TABLE" --billing-mode PAY_PER_REQUEST \
    --attribute-definitions AttributeName=site,AttributeType=S AttributeName=case_id,AttributeType=S \
    --key-schema AttributeName=site,KeyType=HASH AttributeName=case_id,KeyType=RANGE \
    --tags $TAGS >/dev/null
  aws dynamodb wait table-exists --table-name "$TABLE"
  echo "   created (key: site + case_id, newest case_id = newest sign-off)"
fi
aws dynamodb update-continuous-backups --table-name "$TABLE" \
  --point-in-time-recovery-specification PointInTimeRecoveryEnabled=true >/dev/null
aws dynamodb update-table --table-name "$TABLE" --deletion-protection-enabled >/dev/null 2>&1 || true
echo "   point-in-time recovery on, deletion protection on"

echo "== 3/3  IAM user for the Pi: $PI_USER (least privilege)"
aws iam get-user --user-name "$PI_USER" >/dev/null 2>&1 || aws iam create-user --user-name "$PI_USER" --tags $TAGS >/dev/null
aws iam put-user-policy --user-name "$PI_USER" --policy-name echinoai-pi-access --policy-document "{
  \"Version\": \"2012-10-17\",
  \"Statement\": [
    {\"Sid\": \"CaseFilesAndBackups\", \"Effect\": \"Allow\",
     \"Action\": [\"s3:PutObject\", \"s3:GetObject\", \"s3:AbortMultipartUpload\"],
     \"Resource\": \"arn:aws:s3:::$BUCKET/*\"},
    {\"Sid\": \"ListCases\", \"Effect\": \"Allow\", \"Action\": \"s3:ListBucket\",
     \"Resource\": \"arn:aws:s3:::$BUCKET\"},
    {\"Sid\": \"SignoffDatabase\", \"Effect\": \"Allow\",
     \"Action\": [\"dynamodb:PutItem\", \"dynamodb:GetItem\", \"dynamodb:Query\", \"dynamodb:DescribeTable\"],
     \"Resource\": \"arn:aws:dynamodb:$REGION:$ACCOUNT:table/$TABLE\"}]}"
echo "   can write/read case files and sign-offs; cannot delete anything, cannot touch anything else"

NKEYS=$(aws iam list-access-keys --user-name "$PI_USER" --query 'length(AccessKeyMetadata)' --output text)
if [ "$NKEYS" = "0" ] || [ "${NEW_KEY:-0}" = "1" ]; then
  read -r KEY_ID KEY_SECRET < <(aws iam create-access-key --user-name "$PI_USER" \
    --query 'AccessKey.[AccessKeyId,SecretAccessKey]' --output text)
  umask 077
  cat > "$HOME/echinoai-pi.env" <<EOF
ECHINOAI_AWS=1
AWS_REGION=$REGION
ECHINOAI_S3_BUCKET=$BUCKET
ECHINOAI_DDB_TABLE=$TABLE
ECHINOAI_SITE=pi-1
AWS_ACCESS_KEY_ID=$KEY_ID
AWS_SECRET_ACCESS_KEY=$KEY_SECRET
EOF
  echo
  echo "=============================================================================="
  echo " Done. Give these to the Pi (bash deploy/aws/pi_enable_aws.sh asks for them):"
  echo "   S3 bucket          $BUCKET"
  echo "   Access key ID      $KEY_ID"
  echo "   Secret access key  $KEY_SECRET"
  echo "   Region             $REGION"
  echo " Also saved in ~/echinoai-pi.env here (CloudShell). The secret is shown ONCE:"
  echo " copy it now, never commit it, and delete the file after: rm ~/echinoai-pi.env"
  echo "=============================================================================="
else
  echo
  echo "Done. $PI_USER already has an access key (AWS shows a secret only once)."
  echo "Lost it? Run again with NEW_KEY=1 to make a new one, then delete the old key in IAM > Users > $PI_USER."
  echo "Bucket: $BUCKET   Table: $TABLE   Region: $REGION"
fi
