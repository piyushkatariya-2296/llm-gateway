# Deploying LLM Gateway to AWS

This guide provides step-by-step instructions for deploying **LLM Gateway** to AWS using **EC2 with Docker** (primary) or **AWS Lambda + API Gateway** (serverless option).

---

## Prerequisites

- An AWS account with permissions to manage EC2, VPC Security Groups, IAM, and (for serverless) ECR, Lambda, and API Gateway.
- [AWS CLI v2](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) configured (`aws configure`).
- Valid API keys for your LLM providers:
  - `GEMINI_API_KEY` (Google AI Studio)
  - `GROQ_API_KEY` (Groq Console)
- A strong gateway client key for `GATEWAY_API_KEY` (e.g., generated with `openssl rand -hex 32`).

---

## Option 1: EC2 with Docker & Docker Compose (Recommended for Always-On Gateway)

### 1. Create a Security Group

Allow SSH (`22`) from your IP and HTTP (`8000`, or `80`/`443` behind a reverse proxy) for API traffic:

```bash
VPC_ID=$(aws ec2 describe-vpcs --filters "Name=isDefault,Values=true" --query "Vpcs[0].VpcId" --output text)

SG_ID=$(aws ec2 create-security-group \
  --group-name llm-gateway-sg \
  --description "Security group for LLM Gateway" \
  --vpc-id "$VPC_ID" \
  --query "GroupId" --output text)

# Restrict SSH to your public IP
MY_IP=$(curl -s https://checkip.amazonaws.com)
aws ec2 authorize-security-group-ingress --group-id "$SG_ID" --protocol tcp --port 22 --cidr "${MY_IP}/32"

# Allow gateway traffic on port 8000 (or restrict to your app's CIDR / ALB)
aws ec2 authorize-security-group-ingress --group-id "$SG_ID" --protocol tcp --port 8000 --cidr 0.0.0.0/0
```

### 2. Launch an EC2 Instance

Launch an Ubuntu 22.04 `t3.small` instance (2 vCPU, 2 GB RAM):

```bash
AMI_ID=$(aws ssm get-parameters \
  --names /aws/service/canonical/ubuntu/server/22.04/stable/current/amd64/hvm/ebs-gp2/ami-id \
  --query "Parameters[0].Value" --output text)

INSTANCE_ID=$(aws ec2 run-instances \
  --image-id "$AMI_ID" \
  --instance-type t3.small \
  --key-name YOUR_KEY_PAIR_NAME \
  --security-group-ids "$SG_ID" \
  --tag-specifications 'ResourceType=instance,Tags=[{Key=Name,Value=llm-gateway}]' \
  --query "Instances[0].InstanceId" --output text)

aws ec2 wait instance-running --instance-ids "$INSTANCE_ID"

PUBLIC_IP=$(aws ec2 describe-instances \
  --instance-ids "$INSTANCE_ID" \
  --query "Reservations[0].Instances[0].PublicIpAddress" --output text)

echo "EC2 Public IP: $PUBLIC_IP"
```

### 3. Install Docker and Docker Compose on EC2

SSH into the instance:

```bash
ssh -i /path/to/YOUR_KEY_PAIR.pem ubuntu@"$PUBLIC_IP"
```

Run on the EC2 host:

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl gnupg git
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
sudo chmod a+r /etc/apt/keyrings/docker.gpg

echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
  $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
  sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
sudo usermod -aG docker "$USER"
newgrp docker
```

### 4. Clone the Repository and Configure Environment

```bash
git clone https://github.com/YOUR_USERNAME/llm-gateway.git
cd llm-gateway
cp .env.example .env
```

Edit `.env` with your production keys:

```dotenv
GEMINI_API_KEY=your_real_gemini_key
GROQ_API_KEY=your_real_groq_key
GATEWAY_API_KEY=$(openssl rand -hex 32)
DATABASE_URL=postgresql://gateway:gateway_password@postgres:5432/llm_gateway
ENVIRONMENT=production
```

### 5. Build and Start the Service

```bash
# Build and start gateway + PostgreSQL
docker compose up -d --build

# Check container health and logs
docker compose ps
docker compose logs -f gateway
```

### 6. Verify the Deployment

From your local machine:

```bash
curl http://"$PUBLIC_IP":8000/health

curl -X POST http://"$PUBLIC_IP":8000/v1/chat \
  -H "Content-Type: application/json" \
  -H "X-API-Key: YOUR_GATEWAY_API_KEY" \
  -d '{"messages":[{"role":"user","content":"Hello from AWS EC2!"}],"model":"auto"}'
```

> **Production tip:** Place an Application Load Balancer (ALB) or Nginx/Caddy reverse proxy in front of port `8000` to terminate TLS (HTTPS) on port `443`.

---

## Option 2: AWS Lambda + API Gateway (Container Image)

You can run the same FastAPI container on AWS Lambda using the [AWS Lambda Web Adapter](https://github.com/awslabs/aws-lambda-web-adapter) extension without modifying application code.

### 1. Create an ECR Repository & Push Image

```bash
AWS_REGION=us-east-1
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
REPO_URI="${ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com/llm-gateway"

aws ecr create-repository --repository-name llm-gateway --region "$AWS_REGION"
aws ecr get-login-password --region "$AWS_REGION" | docker login --username AWS --password-stdin "${ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"
```

Create a thin `Dockerfile.lambda` extending your image with the Lambda Web Adapter:

```dockerfile
FROM llm-gateway:latest
COPY --from=public.ecr.aws/awsguru/aws-lambda-adapter:0.8.4 /lambda-adapter /opt/extensions/lambda-adapter
ENV PORT=8000
ENV DATABASE_URL=sqlite:////tmp/gateway.db
```

Build and push:

```bash
docker build -t llm-gateway:latest .
docker build -f Dockerfile.lambda -t "${REPO_URI}:latest" .
docker push "${REPO_URI}:latest"
```

### 2. Create the Lambda Function

```bash
# Create execution role (once)
aws iam create-role \
  --role-name llm-gateway-lambda-role \
  --assume-role-policy-document '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"lambda.amazonaws.com"},"Action":"sts:AssumeRole"}]}'

aws iam attach-role-policy \
  --role-name llm-gateway-lambda-role \
  --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole

ROLE_ARN="arn:aws:iam::${ACCOUNT_ID}:role/llm-gateway-lambda-role"

aws lambda create-function \
  --function-name llm-gateway \
  --package-type Image \
  --code ImageUri="${REPO_URI}:latest" \
  --role "$ROLE_ARN" \
  --timeout 60 \
  --memory-size 512 \
  --environment "Variables={GEMINI_API_KEY=your_key,GROQ_API_KEY=your_key,GATEWAY_API_KEY=your_gw_key,DATABASE_URL=sqlite:////tmp/gateway.db}"
```

> **Note:** On Lambda, `/tmp` is ephemeral per execution environment. For persistent request analytics across invocations, point `DATABASE_URL` to an Amazon RDS PostgreSQL instance.

### 3. Expose via HTTP API Gateway

```bash
API_ENDPOINT=$(aws apigatewayv2 create-api \
  --name llm-gateway-api \
  --protocol-type HTTP \
  --target "arn:aws:lambda:${AWS_REGION}:${ACCOUNT_ID}:function:llm-gateway" \
  --query "ApiEndpoint" --output text)

aws lambda add-permission \
  --function-name llm-gateway \
  --statement-id apigateway-invoke \
  --action lambda:InvokeFunction \
  --principal apigateway.amazonaws.com

echo "API Gateway URL: $API_ENDPOINT"
curl "${API_ENDPOINT}/health"
```

---

## Estimated Monthly AWS Costs

| Deployment Option | Components | Approx. Monthly Cost (USD) |
| --- | --- | --- |
| **EC2 (Single Node)** | `t3.small` (~$15/mo) + 20 GB gp3 EBS (~$1.60/mo) | **~$17/mo** |
| **Lambda + API Gateway** | 100k requests/mo, 512 MB, ~500 ms avg + HTTP API | **~$1–$3/mo** (mostly free tier) |
| **Managed Postgres (Optional)** | RDS `db.t4g.micro` (if not using container Postgres) | **~$12–$15/mo** |

---

## Security & Monitoring Best Practices

- **Secrets Management:** Store `GEMINI_API_KEY`, `GROQ_API_KEY`, and `GATEWAY_API_KEY` in **AWS Secrets Manager** or **SSM Parameter Store** instead of plain `.env` files on disk, and grant the EC2 instance profile or Lambda role least-privilege read access.
- **HTTPS Everywhere:** Terminate TLS using an Application Load Balancer (ACM certificate), CloudFront, or API Gateway.
- **Logging & Alerts:** Forward container stdout/stderr to **Amazon CloudWatch Logs** (using the `awslogs` Docker log driver on EC2) and create alarms on HTTP `5xx` rates or circuit-breaker `open` transitions via `/health`.
- **Network Isolation:** Restrict EC2 inbound port `8000` to your ALB or VPC CIDR, and place RDS PostgreSQL in private subnets.
