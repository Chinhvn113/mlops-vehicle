# Official MLflow image + boto3 so the server can proxy artifacts to S3 (LabInstanceProfile creds via IMDSv2).
FROM ghcr.io/mlflow/mlflow:v3.18.0@sha256:257204c77980b0f3450a26eb6089e487603fcdd4509529eadaf88f90669f5c13
RUN pip install --no-cache-dir boto3==1.44.20
