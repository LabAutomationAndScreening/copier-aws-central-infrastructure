from ephemeral_pulumi_deploy import AwsRoleKind
from lab_auto_pulumi import AwsAccountInfo
from pulumi.automation import ConfigValue

from .github_oidc_lib import infra_deploy_role_name
from .github_oidc_lib import infra_preview_role_name
from .workload_params import load_workload_info


def workload_account_aws_profile(account: AwsAccountInfo) -> str:
    return f"central-infra-workload-{account.id}"


def workload_aws_profile_roles(role_kind: AwsRoleKind, *, stack_config: dict[str, str | ConfigValue]) -> dict[str, str]:
    """Map the AWS profile of every workload account to the ARN of the role it assumes.

    This covers every workload account, not only those the program creates providers for, because Pulumi can still
    need the provider saved in the stack's state to delete the resources of an account that the program dropped.
    """
    github_repo_name = stack_config["proj:github_repo_name"]
    assert isinstance(github_repo_name, str)
    home_region = stack_config["proj:aws_org_home_region"]
    assert isinstance(home_region, ConfigValue)
    if role_kind == AwsRoleKind.DEPLOY:
        role_name = infra_deploy_role_name(github_repo_name)
    else:
        role_name = infra_preview_role_name(github_repo_name)
    workloads_info, _ = load_workload_info(aws_home_region=home_region.value)
    profile_roles: dict[str, str] = {}
    for workload in workloads_info.values():
        for account in [*workload.prod_accounts, *workload.staging_accounts, *workload.dev_accounts]:
            profile_roles[workload_account_aws_profile(account)] = f"arn:aws:iam::{account.id}:role/{role_name}"
    return profile_roles
