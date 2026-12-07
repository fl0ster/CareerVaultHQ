# The Lambda images of the managed service (docs/managed-aws.md): CI's app or scraper image
# (BASE) plus the AWS Lambda Web Adapter. The adapter runs the image's own web server and turns
# Lambda events into HTTP requests: Function URL requests as they are, anything else (SQS
# messages, the scrape schedule, admin actions) as POST /_lambda/event. Built for arm64 by
# .github/workflows/deploy-aws.yml:
#
#   docker buildx build --platform linux/arm64 -f deploy/aws/lambda.Dockerfile \
#     --build-arg BASE=ghcr.io/<owner>/careervaulthq:main deploy/aws
ARG BASE=ghcr.io/fl0ster/careervaulthq:main

FROM public.ecr.aws/awsguru/aws-lambda-adapter:0.9.1 AS adapter

FROM ${BASE}
USER root
COPY --from=adapter /lambda-adapter /opt/extensions/lambda-adapter
# The AWS SDK (the "aws" extra of both packages): SQS, S3 and STS, SSM, Lambda.
RUN pip install --no-cache-dir "boto3>=1.35"

# Lambda's file system is read-only but for /tmp: home, TeX's caches and Python's bytecode go
# there or nowhere. The function's settings (Terraform) say which app it is.
ENV HOME=/tmp \
    TEXMFVAR=/tmp/texmf-var \
    TEXMFCONFIG=/tmp/texmf-config \
    PYTHONDONTWRITEBYTECODE=1 \
    AWS_LWA_PASS_THROUGH_PATH=/_lambda/event \
    AWS_LWA_ASYNC_INIT=true
USER 1001
