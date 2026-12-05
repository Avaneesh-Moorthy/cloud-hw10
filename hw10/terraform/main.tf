# =============================================================================
# HW10 - HW2 files + HW4 services + HW5 database logging + HW8 load balancing,
# declared with Terraform. Everything created here is named hw10-* and is removed
# by `terraform destroy`; the reused HW2 bucket and the project's APIs are kept.
# =============================================================================

locals {
  labels      = { hw = "hw10" }
  hc_ranges   = ["35.191.0.0/16", "209.85.152.0/22", "209.85.204.0/22"] # Google health-check probers
  topic_path  = "projects/${var.project_id}/topics/${google_pubsub_topic.forbidden.name}"
  web_sa      = "serviceAccount:${google_service_account.web.email}"
  listener_sa = "serviceAccount:${google_service_account.listener.email}"
}

# ------------------------------------------------------------------- APIs
# Already enabled by earlier homework; disable_on_destroy=false keeps them enabled after destroy.
resource "google_project_service" "apis" {
  for_each = toset(["compute.googleapis.com", "sqladmin.googleapis.com", "pubsub.googleapis.com",
  "logging.googleapis.com", "secretmanager.googleapis.com", "iam.googleapis.com"])
  service            = each.value
  disable_on_destroy = false
}

# ------------------------------------------------------- service accounts
resource "google_service_account" "web" {
  account_id   = "hw10-web"
  display_name = "HW10 web servers"
  depends_on   = [google_project_service.apis]
}

resource "google_service_account" "listener" {
  account_id   = "hw10-listener"
  display_name = "HW10 Pub/Sub listener VM"
  depends_on   = [google_project_service.apis]
}

# web servers: read pages, publish forbidden requests, write logs, connect to Cloud SQL, read the DB password
resource "google_storage_bucket_iam_member" "web_pages" {
  bucket = data.google_storage_bucket.pages.name
  role   = "roles/storage.objectViewer"
  member = local.web_sa
}

resource "google_project_iam_member" "web" {
  for_each = toset(["roles/logging.logWriter", "roles/cloudsql.client"])
  project  = var.project_id
  role     = each.value
  member   = local.web_sa
}

resource "google_pubsub_topic_iam_member" "web_publish" {
  topic  = google_pubsub_topic.forbidden.name
  role   = "roles/pubsub.publisher"
  member = local.web_sa
}

resource "google_secret_manager_secret_iam_member" "web_db_password" {
  secret_id = google_secret_manager_secret.db_password.id
  role      = "roles/secretmanager.secretAccessor"
  member    = local.web_sa
}

# listener: pull from the subscription, append its log file in the HW10 bucket
resource "google_pubsub_subscription_iam_member" "listener_pull" {
  subscription = google_pubsub_subscription.forbidden.name
  role         = "roles/pubsub.subscriber"
  member       = local.listener_sa
}

resource "google_storage_bucket_iam_member" "listener_logs" {
  bucket = google_storage_bucket.hw10.name
  role   = "roles/storage.objectUser"
  member = local.listener_sa
}

# ---------------------------------------------------------------- buckets
data "google_storage_bucket" "pages" { # reused HW2 bucket (read only, never modified)
  name = var.pages_bucket
}

resource "google_storage_bucket" "hw10" { # new bucket for the listener's log file
  name                        = "${var.project_id}-hw10-logs"
  location                    = upper(var.region)
  uniform_bucket_level_access = true
  force_destroy               = true # destroy also deletes the log objects
  labels                      = local.labels
}

# ---------------------------------------------------------------- Pub/Sub
resource "google_pubsub_topic" "forbidden" {
  name       = "hw10-forbidden"
  labels     = local.labels
  depends_on = [google_project_service.apis]
}

resource "google_pubsub_subscription" "forbidden" {
  name                 = "hw10-forbidden-sub"
  topic                = google_pubsub_topic.forbidden.id
  ack_deadline_seconds = 30
  labels               = local.labels
}

# --------------------------------------------------------------- Cloud SQL
resource "random_id" "db_suffix" { # Cloud SQL names cannot be reused for a week after deletion
  byte_length = 2
}

resource "random_password" "db" {
  length  = 24
  special = false
}

resource "google_secret_manager_secret" "db_password" {
  secret_id = "hw10-db-password"
  labels    = local.labels
  replication {
    auto {}
  }
  depends_on = [google_project_service.apis]
}

resource "google_secret_manager_secret_version" "db_password" {
  secret      = google_secret_manager_secret.db_password.id
  secret_data = random_password.db.result
}

resource "google_sql_database_instance" "db" {
  name                = "hw10-db-${random_id.db_suffix.hex}"
  database_version    = "MYSQL_8_0"
  region              = var.region
  deletion_protection = false # temporary instance: terraform destroy must be able to delete it

  settings {
    tier              = var.db_tier
    edition           = "ENTERPRISE"
    availability_type = "ZONAL"
    disk_size         = 10
    disk_autoresize   = false
    user_labels       = local.labels
    backup_configuration {
      enabled = false
    }
    ip_configuration {
      ipv4_enabled = true # reached only through the Cloud SQL connector (IAM + TLS), no authorized networks
    }
  }
  depends_on = [google_project_service.apis]
}

resource "google_sql_database" "app" {
  name     = "hw10"
  instance = google_sql_database_instance.db.name
}

resource "google_sql_user" "app" {
  name     = "hw10app"
  instance = google_sql_database_instance.db.name
  host     = "%"
  password = random_password.db.result
}
