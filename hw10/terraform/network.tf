# --------------------------------------------------------------- firewall (default network)
resource "google_compute_firewall" "http" {
  name          = "hw10-allow-http"
  network       = "default"
  direction     = "INGRESS"
  source_ranges = ["0.0.0.0/0"]
  target_tags   = ["hw10-web"]
  allow {
    protocol = "tcp"
    ports    = ["80"]
  }
  depends_on = [google_project_service.apis]
}

resource "google_compute_firewall" "health_check" {
  name          = "hw10-allow-health-check"
  network       = "default"
  direction     = "INGRESS"
  source_ranges = local.hc_ranges
  target_tags   = ["hw10-web"]
  allow {
    protocol = "tcp"
    ports    = ["80"]
  }
  depends_on = [google_project_service.apis]
}

resource "google_compute_firewall" "ssh" {
  name          = "hw10-allow-ssh"
  network       = "default"
  direction     = "INGRESS"
  source_ranges = ["0.0.0.0/0"]
  target_tags   = ["hw10"]
  allow {
    protocol = "tcp"
    ports    = ["22"]
  }
  depends_on = [google_project_service.apis]
}
