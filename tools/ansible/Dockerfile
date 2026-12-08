# Ansible controller image for Windows hosts (Ansible does not run natively on Windows).
# Includes the AWS Session Manager plugin required by the community.aws.aws_ssm connection.
FROM python:3.11.18-slim-bookworm@sha256:ef56ae98435cc40d8a27020b0b32a9941515acd5840f0fba34858bb34dd362d1
ARG SSM_PLUGIN_VERSION=1.2.835.0
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl ca-certificates git \
 && curl -fsSL -o /tmp/smp.deb "https://s3.amazonaws.com/session-manager-downloads/plugin/${SSM_PLUGIN_VERSION}/ubuntu_64bit/session-manager-plugin.deb" \
 && dpkg -i /tmp/smp.deb && rm -f /tmp/smp.deb \
 && rm -rf /var/lib/apt/lists/*
COPY requirements/ansible.txt /tmp/ansible.txt
COPY ansible/requirements.yml /tmp/collections.yml
RUN pip install --no-cache-dir -r /tmp/ansible.txt \
 && ansible-galaxy collection install -r /tmp/collections.yml -p /usr/share/ansible/collections
ENV ANSIBLE_COLLECTIONS_PATH=/usr/share/ansible/collections \
    ANSIBLE_FORCE_COLOR=1 \
    PYTHONUNBUFFERED=1
WORKDIR /work
