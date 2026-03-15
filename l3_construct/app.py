"""
L3 Constructs — Opinionated, reusable patterns built on top of L2.
We define a custom `LambdaApiService` construct that bundles Lambda +
API Gateway + CloudWatch Logs into a single, reusable building block.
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


# ── Custom L3 Construct ───────────────────────────────────────────────────────

class LambdaApiServiceProps:
    """Typed props for the LambdaApiService construct."""

    def __init__(
        self,
        *,
        function_name: str,
        handler_code: str,
        api_name: str,
        path: str = "hello",
        log_retention: logs.RetentionDays = logs.RetentionDays.ONE_WEEK,
        timeout: Duration = Duration.seconds(10),
    ):
        self.function_name = function_name
        self.handler_code = handler_code
        self.api_name = api_name
        self.path = path
        self.log_retention = log_retention
        self.timeout = timeout


class LambdaApiService(Construct):
    """
    L3 construct: a fully observable Lambda-backed REST API.

    Bundles together:
    - Lambda function with a dedicated CloudWatch Log Group
    - API Gateway REST API with access logging
    - All IAM wiring handled internally

    Usage:
        service = LambdaApiService(self, "MyService", props=LambdaApiServiceProps(...))
        CfnOutput(self, "Url", value=service.endpoint_url)
    """

    def __init__(self, scope: Construct, id: str, *, props: LambdaApiServiceProps):
        super().__init__(scope, id)

        # Lambda log group
        lambda_log_group = logs.LogGroup(
            self, "LambdaLogs",
            log_group_name=f"/aws/lambda/{props.function_name}",
            retention=props.log_retention,
            removal_policy=RemovalPolicy.DESTROY,
        )

        # Lambda function
        self._function = _lambda.Function(
            self, "Function",
            function_name=props.function_name,
            runtime=_lambda.Runtime.PYTHON_3_12,
            handler="index.handler",
            code=_lambda.Code.from_inline(props.handler_code),
            timeout=props.timeout,
            log_group=lambda_log_group,
        )

        # API Gateway log group
        apigw_log_group = logs.LogGroup(
            self, "ApiGwLogs",
            log_group_name=f"/aws/apigateway/{props.function_name}",
            retention=props.log_retention,
            removal_policy=RemovalPolicy.DESTROY,
        )

        # REST API
        self._api = apigw.RestApi(
            self, "Api",
            rest_api_name=props.api_name,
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
                metrics_enabled=True,
            ),
        )

        resource = self._api.root.add_resource(props.path)
        resource.add_method("GET", apigw.LambdaIntegration(self._function))

        # Public surface
        self.endpoint_url: str = f"{self._api.url}{props.path}"
        self.function = self._function
        self.api = self._api


# ── Stack using the L3 construct ──────────────────────────────────────────────

HANDLER_CODE = (
    "import json\n"
    "def handler(event, context):\n"
    "    print('Received event:', json.dumps(event))\n"
    "    return {\n"
    "        'statusCode': 200,\n"
    "        'headers': {'Content-Type': 'application/json'},\n"
    "        'body': json.dumps({'message': 'Hello from L3 construct!'}),\n"
    "    }\n"
)


class L3HelloWorldStack(Stack):
    def __init__(self, scope: Construct, id: str, **kwargs):
        super().__init__(scope, id, **kwargs)

        # One line to get a fully observable Lambda API — that's the L3 power.
        service = LambdaApiService(
            self, "HelloService",
            props=LambdaApiServiceProps(
                function_name="l3-hello-world",
                handler_code=HANDLER_CODE,
                api_name="l3-hello-world-api",
                path="hello",
            ),
        )

        CfnOutput(
            self, "ApiUrl",
            value=service.endpoint_url,
            description="L3 Hello World endpoint",
        )


app = cdk.App()
L3HelloWorldStack(app, "L3HelloWorldStack")
app.synth()
