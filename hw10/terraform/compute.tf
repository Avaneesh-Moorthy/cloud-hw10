# ------------------------------------------------- two web servers, different zones
resource "google_compute_instance" "web" {
  for_each     = var.web_zones
  name         = "hw10-web-${each.key}"
  zone         = each.value
  machine_type = var.web_machine_type
  tags         = ["hw10", "hw10-web"]
  labels       = local.labels

  boot_disk {
    auto_delete = true # boot disk is deleted with the VM
    initialize_params {
      image = "debian-cloud/debian-12"
      size  = 10
    }
  }

  network_interface {
    network = "default"
    access_config {} # ephemeral external IP (apt/pip/git); released with the VM
  }

  service_account {
    email  = google_service_account.web.email
    scopes = ["cloud-platform"]
  }

  metadata = {
    repo           = var.repo_url
    bucket         = var.pages_bucket
    prefix         = var.pages_prefix
    topic          = local.topic_path
    sql-instance   = google_sql_database_instance.db.connection_name
    db-name        = google_sql_database.app.name
    db-user        = google_sql_user.app.name
    db-secret      = google_secret_manager_secret.db_password.secret_id
    startup-script = file("${path.module}/startup_web.sh")
  }

  allow_stopping_for_update = true

  # the web servers start only when everything they use exists and they may use it
  depends_on = [
    google_secret_manager_secret_version.db_password,
    google_secret_manager_secret_iam_member.web_db_password,
    google_project_iam_member.web,
    google_storage_bucket_iam_member.web_pages,
    google_pubsub_topic_iam_member.web_publish,
    google_sql_user.app,
  ]
}

# --------------------------- listener VM (also runs the provided http-client: Ubuntu 24.04 = GLIBC 2.38)
resource "google_compute_instance" "listener" {
  name         = "hw10-listener"
  zone         = var.listener_zone
  machine_type = var.listener_machine_type
  tags         = ["hw10"]
  labels       = local.labels

  boot_disk {
    auto_delete = true
    initialize_params {
      image = "ubuntu-os-cloud/ubuntu-2404-lts-amd64"
      size  = 10
    }
  }

  network_interface {
    network = "default"
    access_config {}
  }

  service_account {
    email  = google_service_account.listener.email
    scopes = ["cloud-platform"]
  }

  metadata = {
    repo           = var.repo_url
    subscription   = google_pubsub_subscription.forbidden.name
    bucket         = google_storage_bucket.hw10.name
    startup-script = file("${path.module}/startup_listener.sh")
  }

  allow_stopping_for_update = true
  depends_on = [
    google_pubsub_subscription_iam_member.listener_pull,
    google_storage_bucket_iam_member.listener_logs,
  ]
}
