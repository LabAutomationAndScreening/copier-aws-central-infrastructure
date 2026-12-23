import random
import string
from typing import override

import pulumi
import pulumi.runtime
import pytest
from lab_auto_pulumi import AwsAccountInfo
from pulumi import ComponentResource
from pytest_mock import MockerFixture

from aws_central_infrastructure.iac_management.lib import create_classic_providers
from aws_central_infrastructure.iac_management.lib import create_providers
from aws_central_infrastructure.iac_management.lib import pulumi_bootstrap
from aws_central_infrastructure.iac_management.lib import workload_account_aws_profile

captured_provider_inputs: dict[str, dict[str, object]] = {}


class Mocks(pulumi.runtime.Mocks):
    @override
    def new_resource(self, args: pulumi.runtime.MockResourceArgs) -> tuple[str, dict[str, object]]:
        if args.typ.startswith("pulumi:providers:"):
            captured_provider_inputs[args.name] = args.inputs
        return (args.name + "_id", args.inputs)

    @override
    def call(self, args: pulumi.runtime.MockCallArgs) -> tuple[dict[str, object], list[tuple[str, str]]]:
        return ({}, [])


def _random_account() -> AwsAccountInfo:
    return AwsAccountInfo(
        id="".join(random.choices(string.digits, k=12)), name="".join(random.choices(string.ascii_lowercase, k=8))
    )


class TestWhenProvidersCreated:
    @pytest.fixture(autouse=True)
    def _setup(self, mocker: MockerFixture) -> None:
        pulumi.runtime.set_mocks(Mocks(), preview=False)
        captured_provider_inputs.clear()
        _ = mocker.patch.object(
            pulumi_bootstrap,
            pulumi_bootstrap.get_config_str.__name__,
            return_value=random.choice(["us-east-1", "us-west-2", "eu-west-1"]),
        )
        self.account = _random_account()

    def _only_provider_inputs(self) -> dict[str, object]:
        assert len(captured_provider_inputs) == 1
        return next(iter(captured_provider_inputs.values()))

    def test_When_classic_providers_created__Then_provider_uses_account_profile(self) -> None:
        @pulumi.runtime.test
        def create() -> None:
            _ = create_classic_providers(aws_accounts=[self.account], parent=ComponentResource("test:Parent", "parent"))

        create()

        inputs = self._only_provider_inputs()
        assert inputs.get("profile") == workload_account_aws_profile(self.account)
        assert "assumeRoles" not in inputs

    def test_When_native_providers_created__Then_provider_uses_account_profile(self) -> None:
        @pulumi.runtime.test
        def create() -> None:
            _ = create_providers(aws_accounts=[self.account], parent=ComponentResource("test:Parent", "parent"))

        create()

        inputs = self._only_provider_inputs()
        assert inputs.get("profile") == workload_account_aws_profile(self.account)
        assert "assumeRole" not in inputs
