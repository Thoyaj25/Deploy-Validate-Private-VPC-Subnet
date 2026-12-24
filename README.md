# Deploy and Validate an Isolated AWS VPC and Subnet

A small CloudFormation lab for AWS networking, infrastructure as code and
DevOps troubleshooting. It intentionally creates no workload or external
network path. The subnet is **isolated**, not a private subnet with NAT egress.

## Architecture

```text
VPC 10.0.0.0/16 (IPv4)
└── Isolated subnet 10.0.1.0/24 (one AZ; no automatic public IPv4)
    └── Explicit route table association
        └── 10.0.0.0/16 → local (automatically added by AWS)
        No Internet/NAT gateway, VPN, VPC endpoint or default route
```

The AZ is not hard-coded; the regional subnet placement is selected by AWS.
The template includes the four resources shown here and outputs their VPC,
subnet and route-table IDs. No IAM resources, EC2 instance, NAT gateway or
public IP are configured. This is a learning foundation, not a complete
production VPC; application security groups, network ACL policy, flow logs,
availability across AZs and workload dependencies require separate design.

## 1. Validate locally (recommended; no AWS account required)

From the repository root, with Python 3.12:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-ci.txt
cfn-lint -t private-vpc.yml -r ap-south-1 us-east-1
python -m unittest discover -s tests -v
```

Expected: lint exits 0; four tests pass. Tests check the exact resource
types, subnet CIDR relationship and public IPv4 setting, explicit route
table association and stack outputs. GitHub Actions performs the same
static checks on PRs with read-only repository permissions, no AWS
credentials and no deployment commands. Installing the tools needs access
to PyPI; validation itself makes no AWS API requests.

Passing static validation does **not** establish that a real AWS stack
has been created or that connectivity has been measured.

## 2. Optional AWS lab (not required for validation)

Only follow this section for an explicitly authorized, disposable AWS
account with a known spending policy. Do not use production accounts or
existing stack names. The following are manual commands, never run by CI.
Review [AWS VPC pricing](https://aws.amazon.com/vpc/pricing/) first; added
workloads, public IPv4, NAT gateways, interface endpoints and other changes
may incur charges.

Prerequisites: AWS CLI v2, an existing authorized sandbox AWS profile with
CloudFormation and the necessary EC2 VPC resource permissions, and a region.
No IAM capability acknowledgment is needed for this template.

```bash
export AWS_PROFILE=your-sandbox-profile
export AWS_DEFAULT_REGION=ap-south-1
export STACK="isolated-vpc-lab-$(date +%s)"
aws sts get-caller-identity
printf 'Region: %s\nStack: %s\n' "$AWS_DEFAULT_REGION" "$STACK"
```

Check the returned account and region against your sandbox before continuing.
If they do not match, stop. Create a new uniquely named lab stack rather than
updating an existing stack:

```bash
aws cloudformation create-stack --stack-name "$STACK" \
  --template-body file://private-vpc.yml
aws cloudformation wait stack-create-complete --stack-name "$STACK"
aws cloudformation describe-stacks --stack-name "$STACK" \
  --query 'Stacks[0].{Status:StackStatus,Outputs:Outputs}' --output json
```

Expected: `CREATE_COMPLETE`. On failure, inspect the earliest failed
resource; do not redeploy repeatedly:

```bash
aws cloudformation describe-stack-events --stack-name "$STACK" \
  --query 'StackEvents[?contains(ResourceStatus, `FAILED`)].[LogicalResourceId,ResourceStatusReason]' \
  --output table
```

## 3. Verify actual route isolation (read-only)

Use output IDs from the exact stack; name tags are not reliable identifiers.

```bash
VPC_ID=$(aws cloudformation describe-stacks --stack-name "$STACK" \
  --query "Stacks[0].Outputs[?OutputKey=='VpcId'].OutputValue | [0]" --output text)
SUBNET_ID=$(aws cloudformation describe-stacks --stack-name "$STACK" \
  --query "Stacks[0].Outputs[?OutputKey=='PrivateSubnetId'].OutputValue | [0]" --output text)
ROUTE_TABLE_ID=$(aws cloudformation describe-stacks --stack-name "$STACK" \
  --query "Stacks[0].Outputs[?OutputKey=='PrivateRouteTableId'].OutputValue | [0]" --output text)
printf '%s\n%s\n%s\n' "$VPC_ID" "$SUBNET_ID" "$ROUTE_TABLE_ID"
```

Stop if any ID is empty or `None`.

```bash
aws ec2 describe-vpcs --vpc-ids "$VPC_ID" \
  --query 'Vpcs[0].{ID:VpcId,CIDR:CidrBlock,State:State}' --output json
aws ec2 describe-subnets --subnet-ids "$SUBNET_ID" \
  --query 'Subnets[0].{VPC:VpcId,CIDR:CidrBlock,PublicIPv4:MapPublicIpOnLaunch,State:State}' --output json
aws ec2 describe-route-tables --route-table-ids "$ROUTE_TABLE_ID" \
  --query 'RouteTables[0].{ID:RouteTableId,VPC:VpcId,Associations:Associations,Routes:Routes}' --output json
aws ec2 describe-route-tables --filters "Name=association.subnet-id,Values=$SUBNET_ID" \
  --query 'RouteTables[].RouteTableId' --output json
```

Pass criteria:

- VPC CIDR is `10.0.0.0/16`; subnet is `10.0.1.0/24` in that VPC.
- Subnet automatic public IPv4 is `false`.
- Filtered route-table IDs contain precisely the output route-table ID and
  its association identifies the output subnet ID.
- Route table contains only an active local IPv4 route for `10.0.0.0/16`.
  There are no default routes (`0.0.0.0/0`) or other external destinations.

These checks verify configured isolation, not packet-level connectivity.
Session Manager also needs a managed node, permissions, and reachability
to Systems Manager endpoints (for example via appropriate VPC endpoints).
This template does not provide any of those; a Session Manager connection
or curl test is not assumed to succeed.

## 4. Cleanup of the optional lab

Confirm the AWS identity, region and stack resources before deletion. Delete
only your newly created lab stack, never a production stack or independently
managed resources:

```bash
aws sts get-caller-identity
printf 'Region: %s\nStack: %s\n' "$AWS_DEFAULT_REGION" "$STACK"
aws cloudformation list-stack-resources --stack-name "$STACK" --output table

# After confirming the account and exact isolated lab stack:
aws cloudformation delete-stack --stack-name "$STACK"
aws cloudformation wait stack-delete-complete --stack-name "$STACK"
```

A successful waiter confirms stack deletion. If deletion fails, inspect
stack events before making changes; do not force-delete unrelated resources.

## Official references

- [VPC subnet types](https://docs.aws.amazon.com/vpc/latest/userguide/configure-subnets.html)
- [VPC subnet route tables](https://docs.aws.amazon.com/vpc/latest/userguide/subnet-route-tables.html)
- [CloudFormation subnet-route-table association](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-ec2-subnetroutetableassociation.html)
- [Session Manager connectivity requirements](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-getting-started-privatelink.html)
- [CloudFormation lint tool](https://github.com/aws-cloudformation/cfn-lint)
