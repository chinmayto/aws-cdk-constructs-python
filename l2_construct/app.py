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
)
from constructs import Construct

HANDLER_CODE = (
    "import json\n"
    "def handler(event, context):\n"
    "    print('Received event:', json.dumps(event))\n"
    "    return {\n"
    "        'statusCode': 200,\n"
    "        'headers': {'Content-Type': 'application/json'},\n"
    "        'body': json.dumps({'message': 'Hello from L2 construct!'}),\n"
    "    }\n"
)


class L2HelloWorldStack(Stack):
    def __init__(self, scope: Construct, id: str, **kwargs):
        super().__init__(scope, id, **kwargs)

        # Explicit log group so we control retention; CDK auto-links it
        lambda_log_group = logs.LogGroup(
            self, "LambdaLogGroup",
            log_group_name="/aws/lambda/l2-hello-world",
            retention=logs.RetentionDays.ONE_WEEK,
            removal_policy=RemovalPolicy.DESTROY,
        )

        # CDK creates the execution role and log permissions automatically
        hello_fn = _lambda.Function(
            self, "HelloFunction",
            function_name="l2-hello-world",
            runtime=_lambda.Runtime.PYTHON_3_12,
            handler="index.handler",
            code=_lambda.Code.from_inline(HANDLER_CODE),
            timeout=Duration.seconds(10),
            log_group=lambda_log_group,
        )

        apigw_log_group = logs.LogGroup(
            self, "ApiGwLogGroup",
            log_group_name="/aws/apigateway/l2-hello-world",
            retention=logs.RetentionDays.ONE_WEEK,
            removal_policy=RemovalPolicy.DESTROY,
        )

        # RestApi automatically creates a deployment and a stage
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

        # LambdaIntegration adds the resource-based invoke policy automatically
        api.root.add_resource("hello").add_method(
            "GET", apigw.LambdaIntegration(hello_fn)
        )

        CfnOutput(self, "ApiUrl", value=f"{api.url}hello", description="L2 Hello World endpoint")


app = cdk.App()
L2HelloWorldStack(app, "L2HelloWorldStack")
app.synth()
