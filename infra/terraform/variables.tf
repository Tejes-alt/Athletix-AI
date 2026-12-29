variable "aws_region" {
  description = "AWS region to deploy ATHLETIX AI infrastructure into."
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Project prefix for resource naming and tagging."
  type        = string
  default     = "athletix-ai"
}

variable "environment" {
  description = "Deployment environment name (e.g. staging, production)."
  type        = string
  default     = "production"
}

variable "vpc_cidr" {
  description = "CIDR block for the VPC."
  type        = string
  default     = "10.20.0.0/16"
}

variable "public_subnet_cidr" {
  description = "CIDR block for the public subnet hosting the reverse proxy / EC2 node."
  type        = string
  default     = "10.20.1.0/24"
}

variable "private_subnet_cidr" {
  description = "CIDR block for the private subnet reserved for internal data services."
  type        = string
  default     = "10.20.2.0/24"
}

variable "availability_zone" {
  description = "Preferred availability zone (defaults to first available when empty)."
  type        = string
  default     = ""
}

variable "instance_type" {
  description = "EC2 instance type for running the ATHLETIX AI Docker Compose stack."
  type        = string
  default     = "t3.large"
}

variable "root_volume_size_gb" {
  description = "Encrypted gp3 root EBS volume size in GiB."
  type        = number
  default     = 50
}

variable "data_volume_size_gb" {
  description = "Encrypted gp3 persistent data EBS volume size in GiB (MongoDB, ChromaDB, videos, exports)."
  type        = number
  default     = 100
}

variable "allowed_ssh_cidrs" {
  description = "CIDR blocks allowed to reach SSH (port 22). Leave empty to disable SSH and use SSM Session Manager."
  type        = list(string)
  default     = []
}

variable "allowed_http_cidrs" {
  description = "CIDR blocks allowed to access HTTP (80) and HTTPS (443)."
  type        = list(string)
  default     = ["0.0.0.0/0"]
}

variable "ssh_key_name" {
  description = "Optional existing EC2 key pair name. Leave empty when using AWS SSM Session Manager."
  type        = string
  default     = ""
}
