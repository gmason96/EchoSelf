terraform {
  required_version = ">= 1.9"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.60" }
  }
}

provider "aws" {
  region = var.region
}

variable "region" {
  type    = string
  default = "us-east-1"
}
variable "env" {
  type    = string
  default = "prod"
}
variable "db_password" {
  type      = string
  sensitive = true
}

# ── Recordings & artifacts: encrypted, versioned, private ────────────
resource "aws_kms_key" "recordings" {
  description             = "Continuity family recordings"
  enable_key_rotation     = true
  deletion_window_in_days = 30
}

resource "aws_s3_bucket" "families" {
  bucket = "continuity-families-${var.env}"
}

resource "aws_s3_bucket_versioning" "families" {
  bucket = aws_s3_bucket.families.id
  versioning_configuration { status = "Enabled" }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "families" {
  bucket = aws_s3_bucket.families.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm     = "aws:kms"
      kms_master_key_id = aws_kms_key.recordings.arn
    }
  }
}

resource "aws_s3_bucket_public_access_block" "families" {
  bucket                  = aws_s3_bucket.families.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# Web static assets (landing/app bundle) behind CloudFront
resource "aws_s3_bucket" "web" {
  bucket = "continuity-web-${var.env}"
}

resource "aws_s3_bucket_public_access_block" "web" {
  bucket                  = aws_s3_bucket.web.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_cloudfront_origin_access_control" "web" {
  name                              = "continuity-web-${var.env}"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

resource "aws_cloudfront_distribution" "web" {
  enabled             = true
  default_root_object = "index.html"
  origin {
    domain_name              = aws_s3_bucket.web.bucket_regional_domain_name
    origin_id                = "web"
    origin_access_control_id = aws_cloudfront_origin_access_control.web.id
  }
  default_cache_behavior {
    allowed_methods        = ["GET", "HEAD"]
    cached_methods         = ["GET", "HEAD"]
    target_origin_id       = "web"
    viewer_protocol_policy = "redirect-to-https"
    forwarded_values {
      query_string = false
      cookies { forward = "none" }
    }
  }
  restrictions {
    geo_restriction { restriction_type = "none" }
  }
  viewer_certificate { cloudfront_default_certificate = true }
}

# ── Postgres ─────────────────────────────────────────────────────────
resource "aws_db_instance" "pg" {
  identifier                = "continuity-${var.env}"
  engine                    = "postgres"
  engine_version            = "16"
  instance_class            = "db.t4g.small"
  allocated_storage         = 20
  storage_encrypted         = true
  db_name                   = "continuity"
  username                  = "continuity"
  password                  = var.db_password
  backup_retention_period   = 7
  deletion_protection       = true
  skip_final_snapshot       = false
  final_snapshot_identifier = "continuity-${var.env}-final"
}

# ── API: App Runner from ECR ─────────────────────────────────────────
resource "aws_ecr_repository" "api" {
  name = "continuity-api"
}

resource "aws_apprunner_service" "api" {
  service_name = "continuity-api-${var.env}"
  source_configuration {
    image_repository {
      image_identifier      = "${aws_ecr_repository.api.repository_url}:latest"
      image_repository_type = "ECR"
      image_configuration { port = "8000" }
    }
    auto_deployments_enabled = true
  }
  health_check_configuration {
    path     = "/readyz"
    protocol = "HTTP"
  }
}

output "cloudfront_domain" { value = aws_cloudfront_distribution.web.domain_name }
output "db_endpoint" { value = aws_db_instance.pg.endpoint }
