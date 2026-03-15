"""
L1 Constructs — CloudFormation resource wrappers (CfnXxx classes).
You control every property explicitly. Verbose but maximum control.
"""

import aws_cdk as cdk
from aws_cdk import (
    Stack,
    aws_iam as iam,
    aws_logs as logs,
)
from aws_cdk import CfnOutput
from aws_cdk.aws_lambda import CfnFunction
from aws_cdk.aws_apigateway import (
    CfnRestApi,
    CfnResource,
    CfnMethod,
    CfnDeployment,
    CfnStage,
    CfnAccount,
)
from aws_cdk.aws_logs import CfnLogGroup
import json
from constructs import Construct


class L1HelloWorldStack(Stack):
    def __init__(self, scope: Construct, id: str, **kwargs):
        super().__init__(scope, id, **kwargs)

        # ── IAM role for Lambda ──────────────────────────────────────────────
        lambda_role = iam.CfnRole(
            self, "LambdaRole",
            assume_role_policy_document={
                "Version": "2012-10-17",
                "Statement": [{
                    "Effect": "Allow",
                    "Principal": {"Service": "lambda.amazonaws.com"},
                    "Action": "sts:AssumeRole",
                }],
            },
            managed_policy_arns=[
                "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
            ],
        )

        # ── CloudWatch Log Group for Lambda ──────────────────────────────────
        lambda_log_group = CfnLogGroup(
            self, "LambdaLogGroup",
            log_group_name="/aws/lambda/l1-hello-world",
            retention_in_days=7,
        )

        # ── Lambda function (inline code) ────────────────────────────────────
        lambda_fn = CfnFunction(
            self, "HelloFunction",
            function_name="l1-hello-world",
            runtime="python3.12",
            handler="index.handler",
            role=lambda_role.attr_arn,
            code=CfnFunction.CodeProperty(
                zip_file="\n".join([
                    "import json",
                    "def handler(event, context):",
                    "    print('Received event:', json.dumps(event))",
                    "    return {",
                    "        'statusCode': 200,",
                    "        'headers': {'Content-Type': 'application/json'},",
                    "        'body': json.dumps({'message': 'Hello from L1 construct!'}),",
                    "    }",
                ])
            ),
            logging_config=CfnFunction.LoggingConfigProperty(
                log_group=lambda_log_group.log_group_name,
                log_format="JSON",
            ),
        )
        lambda_fn.add_dependency(lambda_log_group)

        # ── IAM role for API Gateway to write access logs ────────────────────
        apigw_cw_role = iam.CfnRole(
            self, "ApiGwCloudWatchRole",
            assume_role_policy_document={
                "Version": "2012-10-17",
                "Statement": [{
                    "Effect": "Allow",
                    "Principal": {"Service": "apigateway.amazonaws.com"},
                    "Action": "sts:AssumeRole",
                }],
            },
            managed_policy_arns=[
                "arn:aws:iam::aws:policy/service-role/AmazonAPIGatewayPushToCloudWatchLogs"
            ],
        )

        # Link the role to the API GW account settings (one per region)
        CfnAccount(
            self, "ApiGwAccount",
            cloud_watch_role_arn=apigw_cw_role.attr_arn,
        )

        # ── CloudWatch Log Group for API Gateway access logs ─────────────────
        apigw_log_group = CfnLogGroup(
            self, "ApiGwLogGroup",
            log_group_name="/aws/apigateway/l1-hello-world",
            retention_in_days=7,
        )

        # ── REST API ─────────────────────────────────────────────────────────
        rest_api = CfnRestApi(
            self, "HelloApi",
            name="l1-hello-world-api",
        )

        # /hello resource
        hello_resource = CfnResource(
            self, "HelloResource",
            rest_api_id=rest_api.ref,
            parent_id=rest_api.attr_root_resource_id,
            path_part="hello",
        )

        # Lambda permission so API GW can invoke the function
        lambda_permission = cdk.aws_lambda.CfnPermission(
            self, "LambdaPermission",
            action="lambda:InvokeFunction",
            function_name=lambda_fn.attr_arn,
            principal="apigateway.amazonaws.com",
            source_arn=cdk.Fn.sub(
                "arn:aws:execute-api:${AWS::Region}:${AWS::AccountId}:${ApiId}/*/GET/hello",
                {"ApiId": rest_api.ref},
            ),
        )

        # GET method with Lambda proxy integration
        get_method = CfnMethod(
            self, "HelloGetMethod",
            rest_api_id=rest_api.ref,
            resource_id=hello_resource.ref,
            http_method="GET",
            authorization_type="NONE",
            integration=CfnMethod.IntegrationProperty(
                type="AWS_PROXY",
                integration_http_method="POST",
                uri=cdk.Fn.sub(
                    "arn:aws:apigateway:${AWS::Region}:lambda:path/2015-03-31/functions/${FnArn}/invocations",
                    {"FnArn": lambda_fn.attr_arn},
                ),
            ),
        )

        # Deployment
        deployment = CfnDeployment(
            self, "ApiDeployment",
            rest_api_id=rest_api.ref,
        )
        deployment.add_dependency(get_method)

        # Stage with access logging enabled
        stage = CfnStage(
            self, "ApiStage",
            rest_api_id=rest_api.ref,
            deployment_id=deployment.ref,
            stage_name="prod",
            access_log_setting=CfnStage.AccessLogSettingProperty(
                destination_arn=apigw_log_group.attr_arn,
                format=json.dumps({
                    "requestId": "$context.requestId",
                    "ip": "$context.identity.sourceIp",
                    "httpMethod": "$context.httpMethod",
                    "path": "$context.path",
                    "status": "$context.status",
                    "responseLength": "$context.responseLength",
                }),
            ),
            method_settings=[CfnStage.MethodSettingProperty(
                http_method="*",
                resource_path="/*",
                logging_level="INFO",
                data_trace_enabled=True,
                metrics_enabled=True,
            )],
        )

        # ── Outputs ───────────────────────────────────────────────────────────
        CfnOutput(
            self, "ApiUrl",
            value=cdk.Fn.sub(
                "https://${ApiId}.execute-api.${AWS::Region}.amazonaws.com/prod/hello",
                {"ApiId": rest_api.ref},
            ),
            description="L1 Hello World endpoint",
        )


app = cdk.App()
L1HelloWorldStack(app, "L1HelloWorldStack")
app.synth()
