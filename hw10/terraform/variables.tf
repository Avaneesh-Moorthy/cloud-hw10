variable "project_id" {
  description = "Existing GCP project (reused from earlier homework)"
  type        = string
  default     = "cedar-pottery-508921-u1"
}

variable "region" {
  type    = string
  default = "us-central1"
}

variable "web_zones" {
  description = "One web-server VM per entry: suffix => zone (different zones, same region)"
  type        = map(string)
  default = {
    a = "us-central1-a"
    b = "us-central1-b"
  }
}

variable "listener_zone" {
  type    = string
  default = "us-central1-c"
}

variable "pages_bucket" {
  description = "EXISTING HW2 bucket with the pages (reused, not managed or deleted by Terraform)"
  type        = string
  default     = "cedar-pottery-508921-u1-pages"
}

variable "pages_prefix" {
  type    = string
  default = "pages/"
}

variable "repo_url" {
  description = "Public Git repository the VMs clone the application from"
  type        = string
  default     = "https://github.com/Avaneesh-Moorthy/cloud-hw10.git"
}

variable "web_machine_type" {
  type    = string
  default = "e2-small"
}

variable "listener_machine_type" {
  type    = string
  default = "e2-small"
}

variable "db_tier" {
  type    = string
  default = "db-f1-micro"
}
