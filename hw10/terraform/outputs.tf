output "lb_ip" {
  value = google_compute_address.lb.address
}

output "web_vms" {
  value = { for k, v in google_compute_instance.web : v.name => v.zone }
}

output "listener_vm" {
  value = "${google_compute_instance.listener.name} (${google_compute_instance.listener.zone})"
}

output "sql_instance" {
  value = google_sql_database_instance.db.name
}

output "sql_connection_name" {
  value = google_sql_database_instance.db.connection_name
}

output "hw10_bucket" {
  value = google_storage_bucket.hw10.name
}
