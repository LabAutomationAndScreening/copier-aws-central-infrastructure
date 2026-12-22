import random
import string
from collections.abc import Callable
from types import ModuleType

import pytest
from ephemeral_pulumi_deploy import AwsRoleKind
from ephemeral_pulumi_deploy import run_cli
from lab_auto_pulumi import AwsAccountInfo
from lab_auto_pulumi import AwsLogicalWorkload
from pulumi.automation import ConfigValue
from pytest_mock import MockerFixture

from aws_central_infrastructure.artifact_stores.lib import pulumi_deploy as artifact_stores_deploy
from aws_central_infrastructure.central_networking.lib import pulumi_deploy as central_networking_deploy
from aws_central_infrastructure.iac_management.lib import infra_deploy_role_name
from aws_central_infrastructure.iac_management.lib import infra_preview_role_name
from aws_central_infrastructure.iac_management.lib import pulumi_deploy as iac_management_deploy
from aws_central_infrastructure.iac_management.lib import workload_account_aws_profile
from aws_central_infrastructure.iac_management.lib import workload_aws_profiles


def _random_word() -> str:
    return "".join(random.choices(string.ascii_lowercase, k=8))


def _random_account() -> AwsAccountInfo:
    return AwsAccountInfo(id="".join(random.choices(string.digits, k=12)), name=_random_word())


@pytest.fixture(
    params=[
        pytest.param(artifact_stores_deploy, id="artifact-stores"),
        pytest.param(central_networking_deploy, id="central-networking"),
        pytest.param(iac_management_deploy, id="iac-management"),
    ]
)
def deploy_script(request: pytest.FixtureRequest) -> ModuleType:
    module = request.param
    assert isinstance(module, ModuleType)
    return module


class TestWhenRunCliAsksMainForProfileRoles:
    """Tests for the main function of each deploy script that creates per-account providers directly.

    It is the entry point of the deployment job, so nothing public exposes it.
    """

    @pytest.fixture(autouse=True)
    def _setup(self, deploy_script: ModuleType, mocker: MockerFixture) -> None:
        self.deploy_script = deploy_script
        self.prod_account = _random_account()
        self.staging_account = _random_account()
        self.dev_account = _random_account()
        workloads = [
            AwsLogicalWorkload(name=_random_word(), prod_accounts=[self.prod_account]),
            AwsLogicalWorkload(
                name=_random_word(), staging_accounts=[self.staging_account], dev_accounts=[self.dev_account]
            ),
        ]
        params_dict: dict[str, str] = {}
        self.load_workload_info = mocker.patch.object(
            workload_aws_profiles,
            workload_aws_profiles.load_workload_info.__name__,
            return_value=({workload.name: workload for workload in workloads}, params_dict),
        )
        self.run_cli = mocker.patch.object(deploy_script, run_cli.__name__)

    def _profile_roles_from_main(self, role_kind: AwsRoleKind) -> object:
        self.deploy_script.main()
        self.run_cli.assert_called_once()
        return self.run_cli.call_args.kwargs["aws_profile_roles"](role_kind)

    def _role_arn(self, role_name_func: Callable[[str], str], *, account: AwsAccountInfo) -> str:
        github_repo_name = self.deploy_script.generate_stack_config()["proj:github_repo_name"]
        assert isinstance(github_repo_name, str)
        return f"arn:aws:iam::{account.id}:role/{role_name_func(github_repo_name)}"

    @pytest.mark.parametrize(
        ("role_kind", "role_name_func"),
        [
            pytest.param(AwsRoleKind.PREVIEW, infra_preview_role_name, id="preview"),
            pytest.param(AwsRoleKind.DEPLOY, infra_deploy_role_name, id="deploy"),
        ],
    )
    def test_Then_every_workload_account_profile_has_role_of_that_kind(
        self, role_kind: AwsRoleKind, role_name_func: Callable[[str], str]
    ) -> None:
        profile_roles = self._profile_roles_from_main(role_kind)

        assert profile_roles == {
            workload_account_aws_profile(self.prod_account): self._role_arn(role_name_func, account=self.prod_account),
            workload_account_aws_profile(self.staging_account): self._role_arn(
                role_name_func, account=self.staging_account
            ),
            workload_account_aws_profile(self.dev_account): self._role_arn(role_name_func, account=self.dev_account),
        }

    def test_Then_workload_accounts_are_looked_up_in_org_home_region(self) -> None:
        home_region = self.deploy_script.generate_stack_config()["proj:aws_org_home_region"]
        assert isinstance(home_region, ConfigValue)

        _ = self._profile_roles_from_main(random.choice(list(AwsRoleKind)))

        self.load_workload_info.assert_called_once_with(aws_home_region=home_region.value)
