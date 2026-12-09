"""Google credentials for the Pub/Sub scripts, taken from the active `gcloud` login.

This Mac's Application Default Credentials belong to an older login without rights in
adsp32030-finalproject (PERMISSION_DENIED), and bill to another quota project. Rather than
overwrite them, the Pub/Sub clients use a short-lived token from `gcloud auth print-access-token`
(the project owner's login; valid ~1 hour, enough for a replay) and this project for quota.
"""
import subprocess

from google.oauth2.credentials import Credentials

PROJECT = "adsp32030-finalproject"


def gcloud_credentials():
    token = subprocess.run(["gcloud", "auth", "print-access-token"], check=True,
                           capture_output=True, text=True).stdout.strip()
    return Credentials(token=token, quota_project_id=PROJECT)
