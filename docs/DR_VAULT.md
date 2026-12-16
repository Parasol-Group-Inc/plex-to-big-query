# The recovery vault: what goes in it (2026-12-03)

The cloud copies (docs/DISASTER_RECOVERY.md, "Off-project copies") protect the **data**. They all
live inside Google Cloud, under the same company folder and billing account. The vault is for the
case they cannot cover: Google access itself is gone (the Workspace account, the folder, billing,
or both Owners). It holds what a person needs to **get back in and start again**, outside Google.

## Where: Zoho Vault (decided 2026-12-03, Emilio)

A **shared folder "Plex ETL recovery"** in the company's Zoho Vault, shared with at least **Emilio,
Jennilyn and Mason** (org super admin), with Mason as a folder owner too, so it never depends on one
person. One Zoho Vault secret per numbered item below; attach the files (`OAODBC64.LIC`,
`terraform.tfvars`) to their secret.

**Zoho must not depend on Google.** If people sign in to Zoho with Google (SSO), losing Google access
locks the vault too, which is exactly the case it exists for. At least two of the three need a
Zoho sign-in that works without Google (a Zoho password with its own 2-step verification), and the
Zoho Vault **master passphrase** recovery set up (Vault > Settings > Emergency access / recovery).

Never in git, Monday, Slack, email, a Claude Doc or a chat. Claude never types these values: a
person copies them from Secret Manager (`gcloud secrets versions access latest --secret=NAME
--project=voxdatalake`) into Zoho Vault.

## What

Values marked **(SM)** are also in Secret Manager in voxdatalake **and** copied weekly to the DR
project (`dr-secret-mirror`). The vault copy is for when neither project can be opened.

### 1. Getting back into Google Cloud
- Who can create projects and link billing in the company folder `232835607810` (Mason, org super admin).
- Billing account id that pays for voxdatalake (Billing > Account management).
- The two Owners of `voxdatalake` and of `voxdatalake-dr` (Emilio, Jennilyn), and each one's
  2-step recovery codes (each person keeps their own; the vault records who holds them).
- DR project id: `voxdatalake-dr`; bucket `gs://voxdatalake-dr-backup`; datasets `dr_backup`, `dr_meta`.

### 2. Plex (company user gcp.odbc.vox, docs/PLEX_CREDENTIALS.md)
- ODBC user and password, host / port / company code **(SM: plex-odbc-user, plex-odbc-password, plex-company-code)**.
- Plex IAM access token for ODBC **(SM: plex-access-token-prod)**.
- Plex web login for the screens **(SM: plex-portal-username, plex-portal-password)**.
- REST API consumer key and secret, and the Developer Portal app's name **(SM: plex-api-consumer-key, plex-api-consumer-secret)**.
- Who at Plex issues new credentials (the Plex champion via Jennilyn; Plex support case link).

### 3. The ODBC driver
- The licence file `OAODBC64.LIC` (attach it) and the driver package name and version (in
  `gs://voxdatalake-build-assets/plex-odbc-driver/`, copied weekly to the DR bucket).
- Where the vendor package came from and who can download it again (Plex support).

### 4. Email, Monday, QuickBooks [other company]
- SendGrid API key **(SM: sendgrid-api-key)**, the SendGrid account owner (BizOps) and the verified
  sender `bizops@voxnutrition.com`.
- Monday API token used by the Label Design push **(SM: monday-api-key; today Jennette's personal
  token)** and the Monday sync token **(SM: monday-sync-token)**; who can issue new ones (Jennette).
- QuickBooks client id, secret and refresh token **(SM: qbo-*)** and the Intuit app owner. [other company] Not Vox: to move out of this project (pending sheet, 2026-12-16).

### 5. Deploy settings
- `terraform/terraform.tfvars` (attach it) **(SM: terraform-tfvars, kept current by ./scripts/deploy.sh)**.
- GitHub: the org `Parasol-Group-Inc`, the repo, and who is an org admin (repo access for
  `emiliodom` / `emiliodparasol` has silently reverted twice).

### 6. Things built by hand outside this repo
- The manual-data app v2 ("Vox Goals"): its Apps Script project id and owner account.
- Looker Studio reports: their owner account (not backed up anywhere; ownership matters).

## Keeping it current

Update the vault entry the same day a credential is rotated (docs/PLEX_CREDENTIALS.md, "Rotation").
Once a quarter, one Owner opens the vault and checks each item still works; record the date in
docs/OPEN_ITEMS.md D48.
