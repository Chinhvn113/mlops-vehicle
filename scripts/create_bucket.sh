#!/usr/bin/env bash
# Create/configure the artifacts bucket with the AWS CLI (idempotent).
# Used because the Learner Lab SCP denies s3:GetBucketObjectLockConfiguration, which the
# Terraform AWS provider reads after creating a bucket (set create_bucket = false in tfvars).
#   bash scripts/create_bucket.sh mlops-vehicle-<account-id> [region]
set -euo pipefail
B="${1:?bucket name}"; REGION="${2:-us-east-1}"
if ! aws s3api head-bucket --bucket "$B" >/dev/null 2>&1; then
  aws s3api create-bucket --bucket "$B" --region "$REGION" >/dev/null
fi
aws s3api put-public-access-block --bucket "$B" --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api put-bucket-versioning --bucket "$B" --versioning-configuration Status=Enabled
aws s3api put-bucket-encryption --bucket "$B" --server-side-encryption-configuration \
  '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'
aws s3api put-bucket-lifecycle-configuration --bucket "$B" --lifecycle-configuration \
  '{"Rules":[{"ID":"expire-old-backups","Status":"Enabled","Filter":{"Prefix":"backups/"},"Expiration":{"Days":30},"NoncurrentVersionExpiration":{"NoncurrentDays":7}}]}' >/dev/null
aws s3api put-bucket-tagging --bucket "$B" --tagging 'TagSet=[{Key=Project,Value=mlops-vehicle},{Key=ManagedBy,Value=cli}]'
echo "bucket $B ready"
