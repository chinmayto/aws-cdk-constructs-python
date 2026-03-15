# AWS CDK Constructs Explained: L1, L2, and L3 with Python

If you've ever looked at AWS CDK code and wondered why some stacks are 200 lines and others are 20, the answer is usually *which level of construct* the author chose. This post walks through all three levels using the same real-world example: a simple REST API backed by Lambda, with CloudWatch Logs for both.

---

## The Architecture

```
Client ──HTTPS GET /hello──► API Gateway ──invoke──► Lambda
                                  │                      │
                             Access Logs            Execution Logs
                                  │                      │
                             CloudWatch             CloudWatch
```

---

## What Are CDK Constructs?

CDK constructs are the building blocks of your infrastructure. They come in three flavors:

| Level | Class prefix | Abstraction | Boilerplate |
|-------|-------------|-------------|-------------|
| L1    | `Cfn*`      | Raw CloudFormation resource | Maximum |
| L2    | e.g. `Function`, `RestApi` | Opinionated defaults + helpers | Medium |
| L3    | Custom / `aws-solutions-constructs` | Reusable patterns | Minimum |

---

## L1 — Raw CloudFormation Wrappers

L1 constructs map 1:1 to CloudFormation resources. Every property you'd write in a YAML template, you write here in Python. Nothing is assumed.

**When to use it:** When you need a property that L2 doesn't expose yet, or when you're migrating an existing CloudFormation template.

```python
# You manually create the IAM role...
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

# ...the log group...
lambda_log_group = CfnLogGroup(
    self, "LambdaLogGroup",
    log_group_name="/aws/lambda/l1-hello-world",
    retention_in_days=7,
)

# ...the function itself...
lambda_fn = CfnFunction(
    self, "HelloFunction",
    function_name="l1-hello-world",
    runtime="python3.12",
    handler="index.handler",
    role=lambda_role.attr_arn,
    code=CfnFunction.CodeProperty(zip_file="..."),
    logging_config=CfnFunction.LoggingConfigProperty(
        log_group=lambda_log_group.log_group_name,
        log_format="JSON",
    ),
)

# ...and every API Gateway piece by hand.
rest_api = CfnRestApi(self, "HelloApi", name="l1-hello-world-api")
hello_resource = CfnResource(
    self, "HelloResource",
    rest_api_id=rest_api.ref,
    parent_id=rest_api.attr_root_resource_id,
    path_part="hello",
)
# + CfnMethod, CfnDeployment, CfnStage, CfnPermission...
```

Full code: [`l1_construct/app.py`](l1_construct/app.py)

**Pros:** Full control, no magic.  
**Cons:** Verbose. You own every IAM permission, every dependency, every `add_dependency()` call.

---

## L2 — Curated Constructs with Defaults

L2 constructs are what most CDK users reach for day-to-day. CDK handles IAM roles, Lambda permissions, and log group linking automatically. You focus on *what* you want, not *how* to wire it.

```python
# Log group — explicit so we control retention
lambda_log_group = logs.LogGroup(
    self, "LambdaLogGroup",
    log_group_name="/aws/lambda/l2-hello-world",
    retention=logs.RetentionDays.ONE_WEEK,
    removal_policy=RemovalPolicy.DESTROY,
)

# Lambda — CDK creates the execution role automatically
hello_fn = _lambda.Function(
    self, "HelloFunction",
    runtime=_lambda.Runtime.PYTHON_3_12,
    handler="index.handler",
    code=_lambda.Code.from_inline("..."),
    timeout=Duration.seconds(10),
    log_group=lambda_log_group,
)

# API Gateway — deployment + stage created automatically
api = apigw.RestApi(
    self, "HelloApi",
    deploy_options=apigw.StageOptions(
        access_log_destination=apigw.LogGroupLogDestination(apigw_log_group),
        access_log_format=apigw.AccessLogFormat.json_with_standard_fields(...),
        logging_level=apigw.MethodLoggingLevel.INFO,
    ),
)

# LambdaIntegration adds the resource-based policy automatically
hello_resource = api.root.add_resource("hello")
hello_resource.add_method("GET", apigw.LambdaIntegration(hello_fn))
```

Full code: [`l2_construct/app.py`](l2_construct/app.py)

**Pros:** Dramatically less code. Secure defaults. IDE autocomplete on typed props.  
**Cons:** Occasionally you hit a property that isn't exposed yet and have to escape to L1 via `.node.default_child`.

---

## L3 — Reusable Patterns

L3 constructs are L2 constructs composed into a higher-level, opinionated pattern. You build them yourself (or use `aws-solutions-constructs`). The idea: encode your team's standards once, reuse everywhere.

Here we build a `LambdaApiService` construct that bundles Lambda + API Gateway + CloudWatch Logs into a single unit:

```python
class LambdaApiService(Construct):
    """
    One construct = Lambda + API Gateway + CloudWatch Logs.
    All wiring is internal. Consumers just pass props.
    """

    def __init__(self, scope: Construct, id: str, *, props: LambdaApiServiceProps):
        super().__init__(scope, id)

        # Lambda log group
        lambda_log_group = logs.LogGroup(self, "LambdaLogs", ...)

        # Lambda function
        self._function = _lambda.Function(
            self, "Function",
            log_group=lambda_log_group,
            ...
        )

        # API Gateway with access logging
        apigw_log_group = logs.LogGroup(self, "ApiGwLogs", ...)
        self._api = apigw.RestApi(
            self, "Api",
            deploy_options=apigw.StageOptions(
                access_log_destination=apigw.LogGroupLogDestination(apigw_log_group),
                ...
            ),
        )

        resource = self._api.root.add_resource(props.path)
        resource.add_method("GET", apigw.LambdaIntegration(self._function))

        # Public surface area
        self.endpoint_url = f"{self._api.url}{props.path}"
```

Now using it in a stack is trivial:

```python
class L3HelloWorldStack(Stack):
    def __init__(self, scope: Construct, id: str, **kwargs):
        super().__init__(scope, id, **kwargs)

        service = LambdaApiService(
            self, "HelloService",
            props=LambdaApiServiceProps(
                function_name="l3-hello-world",
                handler_code=HANDLER_CODE,
                api_name="l3-hello-world-api",
                path="hello",
            ),
        )

        CfnOutput(self, "ApiUrl", value=service.endpoint_url)
```

Full code: [`l3_construct/app.py`](l3_construct/app.py)

**Pros:** Maximum reuse. New services get logging, IAM, and API Gateway for free. Enforce team standards in one place.  
**Cons:** Upfront investment to design the construct well. Over-abstraction can hide important details.

---

## Deploying

```bash
# Install dependencies
pip install -r requirements.txt

# Bootstrap your AWS account (once per account/region)
cdk bootstrap

# Deploy whichever level you want
cd l1_construct && cdk deploy
cd l2_construct && cdk deploy
cd l3_construct && cdk deploy
```

Test the endpoint:

```bash
curl https://<api-id>.execute-api.<region>.amazonaws.com/prod/hello
# {"message": "Hello from L2 construct!"}
```

Check logs in CloudWatch:
- Lambda: `/aws/lambda/l2-hello-world`
- API Gateway: `/aws/apigateway/l2-hello-world`

---

## Side-by-Side Comparison

| | L1 | L2 | L3 |
|---|---|---|---|
| Lines of code (this example) | ~130 | ~60 | ~40 (stack) + ~60 (construct) |
| IAM roles | Manual | Auto-generated | Auto-generated |
| Lambda permissions | Manual `CfnPermission` | `LambdaIntegration` handles it | Encapsulated in construct |
| Log group linking | Manual `add_dependency` | `log_group=` prop | Encapsulated in construct |
| Reusability | None | Low | High |
| Escape hatch needed | Never | Rarely | Rarely |

---

## Key Takeaway

- Reach for **L2** by default — it's the sweet spot of control vs. convenience.
- Drop to **L1** only when L2 doesn't expose a property you need.
- Build **L3** when you find yourself copy-pasting the same L2 pattern across stacks.

The CDK docs call this the "construct library" model for a reason: you're building reusable infrastructure components, not just templates.

---

*All code in this post is available in the companion repo. Happy deploying.*
