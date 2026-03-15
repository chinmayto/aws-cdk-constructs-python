"""
L2 Constructs — Higher-level CDK constructs with sensible defaults.
Much less boilerplate; CDK handles IAM, permissions, and log groups for you.
"""

import aws_cdk as cdk
from aws_cdk import (
    Stack,
    Duration,
    RemovalPolicy,
    CfnOutput,
    aws_lambda as _lambda,
    aws_apigateway as apigw,
    aws_logs as logs,
    aws_iam as iam,
)
from constructs import Construct


class L2HelloWorldStack(Stack):
    def __init__(self, scope: Construct, id: str, **kwargs):
        super().__init__(scope, id, **kwargs)

        # ── CloudWatch Log Group for Lambda ──────────────────────────────────
        # Explicit log group so we control retention; CDK auto-links it.
        lambda_log_group = logs.LogGroup(
            self, "LambdaLogGroup",
            log_group_name="/aws/lambda/l2-hello-world",
            retention=logs.RetentionDays.ONE_WEEK,
            removal_policy=RemovalPolicy.DESTROY,
        )

        # ── Lambda function ───────────────────────────────────────────────────
        hello_fn = _lambda.Function(
            self, "HelloFunction",
            function_name="l2-hello-world",
            runtime=_lambda.Runtime.PYTHON_3_12,
            handler="index.handler",
            code=_lambda.Code.from_inline(
                "import json\n"
                "def handler(event, context):\n"
                "    print('Received event:', json.dumps(event))\n"
                "    return {\n"
                "        'statusCode': 200,\n"
                "        'headers': {'Content-Type': 'application/json'},\n"
                "        'body': json.dumps({'message': 'Hello from L2 construct!'}),\n"
                "    }\n"
            ),
            timeout=Duration.seconds(10),
            log_group=lambda_log_group,   # attach our explicit log group
        )

        # ── CloudWatch Log Group for API Gateway access logs ─────────────────
        apigw_log_group = logs.LogGroup(
            self, "ApiGwLogGroup",
            log_group_name="/aws/apigateway/l2-hello-world",
            retention=logs.RetentionDays.ONE_WEEK,
            removal_policy=RemovalPolicy.DESTROY,
        )

        # ── REST API ──────────────────────────────────────────────────────────
        # L2 RestApi automatically creates a deployment and a stage.
        api = apigw.RestApi(
            self, "HelloApi",
            rest_api_name="l2-hello-world-api",
            deploy_options=apigw.StageOptions(
                stage_name="prod",
                access_log_destination=apigw.LogGroupLogDestination(apigw_log_group),
                access_log_format=apigw.AccessLogFormat.json_with_standard_fields(
                    caller=False,
                    http_method=True,
                    ip=True,
                    protocol=True,
                    request_time=True,
                    resource_path=True,
                    response_length=True,
                    status=True,
                    user=False,
                ),
                logging_level=apigw.MethodLoggingLevel.INFO,
                data_trace_enabled=True,
                metrics_enabled=True,
            ),
        )

        # /hello GET — LambdaIntegration wires up permissions automatically
        hello_resource = api.root.add_resource("hello")
        hello_resource.add_method(
            "GET",
            apigw.LambdaIntegration(hello_fn),
        )

        # ── Output ────────────────────────────────────────────────────────────
        CfnOutput(
            self, "ApiUrl",
            value=f"{api.url}hello",
            description="L2 Hello World endpoint",
        )


app = cdk.App()
L2HelloWorldStack(app, "L2HelloWorldStack")
app.synth()
