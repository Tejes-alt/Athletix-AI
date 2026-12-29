output "vpc_id" {
  description = "VPC ID."
  value       = aws_vpc.main.id
}

output "public_subnet_id" {
  description = "Public subnet ID."
  value       = aws_subnet.public.id
}

output "private_subnet_id" {
  description = "Private subnet ID."
  value       = aws_subnet.private.id
}

output "app_security_group_id" {
  description = "Security group ID attached to the application host."
  value       = aws_security_group.app.id
}

output "ecr_backend_repository_url" {
  description = "ECR repository URL for the backend image."
  value       = aws_ecr_repository.backend.repository_url
}

output "ecr_frontend_repository_url" {
  description = "ECR repository URL for the frontend image."
  value       = aws_ecr_repository.frontend.repository_url
}

output "ec2_instance_id" {
  description = "EC2 application host instance ID."
  value       = aws_instance.app.id
}

output "ec2_public_ip" {
  description = "EC2 application host public IP."
  value       = aws_instance.app.public_ip
}

output "data_volume_id" {
  description = "Persistent encrypted EBS data volume ID."
  value       = aws_ebs_volume.data.id
}
