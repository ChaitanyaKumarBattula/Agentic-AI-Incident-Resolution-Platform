# SageMaker
One CPU real-time endpoint for the supplied incident classifier and anomaly detector. The build deploys only a digest-pinned inference container and checksum-verified model bundle after publication to ECR and S3. The Qwen model runs in a private Ollama sidecar, not this endpoint.
