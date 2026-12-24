import ipaddress
from pathlib import Path
import unittest

import yaml


class TemplateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / "private-vpc.yml"
        cls.template = yaml.safe_load(path.read_text(encoding="utf-8"))
        cls.resources = cls.template["Resources"]

    def test_only_network_foundation_resources(self):
        expected = {
            "Vpc": "AWS::EC2::VPC",
            "PrivateSubnet": "AWS::EC2::Subnet",
            "PrivateRouteTable": "AWS::EC2::RouteTable",
            "PrivateSubnetRouteTableAssociation": "AWS::EC2::SubnetRouteTableAssociation",
        }
        self.assertEqual(
            {name: resource["Type"] for name, resource in self.resources.items()},
            expected,
        )
        self.assertNotIn("Transform", self.template)

    def test_subnet_cidr_is_contained_and_no_public_ipv4(self):
        vpc = self.resources["Vpc"]["Properties"]
        subnet = self.resources["PrivateSubnet"]["Properties"]
        self.assertTrue(
            ipaddress.ip_network(subnet["CidrBlock"]).subnet_of(
                ipaddress.ip_network(vpc["CidrBlock"])
            )
        )
        self.assertIs(subnet["MapPublicIpOnLaunch"], False)
        self.assertEqual(subnet["VpcId"], {"Ref": "Vpc"})
        self.assertIs(vpc["EnableDnsSupport"], True)
        self.assertIs(vpc["EnableDnsHostnames"], True)
        self.assertNotIn("Ipv6CidrBlock", subnet)
        self.assertNotIn("AssignIpv6AddressOnCreation", subnet)

    def test_route_table_is_explicitly_associated(self):
        routes = self.resources["PrivateRouteTable"]["Properties"]
        self.assertEqual(routes["VpcId"], {"Ref": "Vpc"})
        assoc = self.resources["PrivateSubnetRouteTableAssociation"]["Properties"]
        self.assertEqual(assoc["SubnetId"], {"Ref": "PrivateSubnet"})
        self.assertEqual(assoc["RouteTableId"], {"Ref": "PrivateRouteTable"})

    def test_outputs_reference_stack_resources(self):
        outputs = self.template["Outputs"]
        expected = {
            "VpcId": "Vpc",
            "PrivateSubnetId": "PrivateSubnet",
            "PrivateRouteTableId": "PrivateRouteTable",
        }
        self.assertEqual(
            {name: output["Value"] for name, output in outputs.items()},
            {name: {"Ref": resource} for name, resource in expected.items()},
        )


if __name__ == "__main__":
    unittest.main()
