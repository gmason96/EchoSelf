# EchoSelf — AWS production skeleton (NOT applied; review before use).
# Target: ECS Fargate (api + worker), ALB, RDS PostgreSQL, ElastiCache Redis,
# Secrets Manager, CloudWatch, KMS, ACM, Route 53.
#
# This file defines the shape of the deployment; sizes and counts are
# intentionally minimal. See DEPLOYMENT.md for the rollout procedure.

terraform {
  required_version = ">= 1.6"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.0" }
  }
}

provider "aws" {
  region = var.aws_region
}

variable "aws_region" { default = "us-east-1" }
variable "app_name" { default = "echoself" }
variable "domain_name" { description = "Public domain, e.g. app.example.com" }
variable "image_tag" { default = "latest" }
variable "db_instance_class" { default = "db.t4g.small" }

# ── Networking ─────────────────────────────────────────────────────────────
module "vpc" {
  source  = "terraform-aws-modules/vpc/aws"
  version = "~> 5.0"

  name            = "${var.app_name}-vpc"
  cidr            = "10.42.0.0/16"
  azs             = ["${var.aws_region}a", "${var.aws_region}b"]
  private_subnets = ["10.42.1.0/24", "10.42.2.0/24"]
  public_subnets  = ["10.42.101.0/24", "10.42.102.0/24"]

  enable_nat_gateway = true
  single_nat_gateway = true
}

# ── Encryption & secrets ───────────────────────────────────────────────────
resource "aws_kms_key" "app" {
  description         = "${var.app_name} data key (RDS, secrets, media bucket)"
  enable_key_rotation = true
}

resource "aws_secretsmanager_secret" "app" {
  name       = "${var.app_name}/app"
  kms_key_id = aws_kms_key.app.arn
  # Values (set out-of-band, never in code): SECRET_KEY, TWILIO_ACCOUNT_SID,
  # TWILIO_AUTH_TOKEN, TWILIO_FROM_NUMBER, TWILIO_VERIFY_SERVICE_SID,
  # ELEVENLABS_API_KEY, OPENAI_API_KEY, DATABASE_URL
}

# ── Data stores ────────────────────────────────────────────────────────────
resource "aws_db_instance" "postgres" {
  identifier             = "${var.app_name}-db"
  engine                 = "postgres"
  engine_version         = "16"
  instance_class         = var.db_instance_class
  allocated_storage      = 50
  storage_encrypted      = true
  kms_key_id             = aws_kms_key.app.arn
  db_name                = var.app_name
  username               = var.app_name
  manage_master_user_password = true
  vpc_security_group_ids = [aws_security_group.db.id]
  db_subnet_group_name   = aws_db_subnet_group.db.name
  backup_retention_period = 7
  deletion_protection    = true
  skip_final_snapshot    = false
  final_snapshot_identifier = "${var.app_name}-final"
}

resource "aws_db_subnet_group" "db" {
  name       = "${var.app_name}-db"
  subnet_ids = module.vpc.private_subnets
}

resource "aws_elasticache_cluster" "redis" {
  cluster_id           = "${var.app_name}-redis"
  engine               = "redis"
  node_type            = "cache.t4g.micro"
  num_cache_nodes      = 1
  subnet_group_name    = aws_elasticache_subnet_group.redis.name
  security_group_ids   = [aws_security_group.redis.id]
}

resource "aws_elasticache_subnet_group" "redis" {
  name       = "${var.app_name}-redis"
  subnet_ids = module.vpc.private_subnets
}

# ── ECS ────────────────────────────────────────────────────────────────────
resource "aws_ecs_cluster" "main" {
  name = var.app_name
  setting {
    name  = "containerInsights"
    value = "enabled"
  }
}

resource "aws_cloudwatch_log_group" "app" {
  name              = "/ecs/${var.app_name}"
  retention_in_days = 30
  kms_key_id        = aws_kms_key.app.arn
}

# Task definitions for "api" (uvicorn, port 8000, behind ALB) and "worker"
# (python -m echoself.worker, no ports) share the same image and pull
# environment from aws_secretsmanager_secret.app. Definitions omitted here
# for brevity — add per your org's ECS module conventions.

# ── Security groups ────────────────────────────────────────────────────────
resource "aws_security_group" "alb" {
  name   = "${var.app_name}-alb"
  vpc_id = module.vpc.vpc_id
  ingress { from_port = 443, to_port = 443, protocol = "tcp", cidr_blocks = ["0.0.0.0/0"] }
  egress  { from_port = 0, to_port = 0, protocol = "-1", cidr_blocks = ["0.0.0.0/0"] }
}

resource "aws_security_group" "app" {
  name   = "${var.app_name}-app"
  vpc_id = module.vpc.vpc_id
  ingress {
    from_port       = 8000
    to_port         = 8000
    protocol        = "tcp"
    security_groups = [aws_security_group.alb.id]
  }
  egress { from_port = 0, to_port = 0, protocol = "-1", cidr_blocks = ["0.0.0.0/0"] }
}

resource "aws_security_group" "db" {
  name   = "${var.app_name}-db"
  vpc_id = module.vpc.vpc_id
  ingress {
    from_port       = 5432
    to_port         = 5432
    protocol        = "tcp"
    security_groups = [aws_security_group.app.id]
  }
}

resource "aws_security_group" "redis" {
  name   = "${var.app_name}-redis"
  vpc_id = module.vpc.vpc_id
  ingress {
    from_port       = 6379
    to_port         = 6379
    protocol        = "tcp"
    security_groups = [aws_security_group.app.id]
  }
}

# ── TLS + DNS ──────────────────────────────────────────────────────────────
resource "aws_acm_certificate" "app" {
  domain_name       = var.domain_name
  validation_method = "DNS"
}

# ALB + listener (443, ACM cert) + Route 53 alias records follow the standard
# pattern; PUBLIC_BASE_URL must be https://${var.domain_name} so Twilio
# webhook signature validation matches.
