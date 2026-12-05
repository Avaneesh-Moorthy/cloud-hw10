# ------------------------- regional external passthrough Network Load Balancer (as in HW8)
resource "google_compute_instance_group" "web" {
  for_each  = google_compute_instance.web
  name      = "hw10-ig-${each.key}"
  zone      = each.value.zone
  instances = [each.value.self_link]
  named_port {
    name = "http"
    port = 80
  }
}

resource "google_compute_region_health_check" "web" {
  name                = "hw10-hc"
  region              = var.region
  check_interval_sec  = 2
  timeout_sec         = 2
  healthy_threshold   = 2
  unhealthy_threshold = 2
  http_health_check {
    port         = 80
    request_path = "/healthz" # answered by web_server.py only once the DB is ready; never logged or stored
  }
}

resource "google_compute_region_backend_service" "web" {
  name                            = "hw10-bs"
  region                          = var.region
  protocol                        = "TCP"
  load_balancing_scheme           = "EXTERNAL"
  session_affinity                = "NONE"
  connection_draining_timeout_sec = 0
  health_checks                   = [google_compute_region_health_check.web.id]

  dynamic "backend" {
    for_each = google_compute_instance_group.web
    content {
      group          = backend.value.id
      balancing_mode = "CONNECTION"
    }
  }
}

resource "google_compute_address" "lb" {
  name   = "hw10-lb-ip"
  region = var.region
}

resource "google_compute_forwarding_rule" "web" {
  name                  = "hw10-fr"
  region                = var.region
  load_balancing_scheme = "EXTERNAL"
  ip_protocol           = "TCP"
  port_range            = "80"
  ip_address            = google_compute_address.lb.address
  backend_service       = google_compute_region_backend_service.web.id
}
