"""Test actual ADK delivery and installation across the phase boundary."""
from test_witness_workflow import WitnessWorkflowTests


class MatchedContractControlsTests(WitnessWorkflowTests):
    policies = ('contract_current_control', 'contract_paired_control')


class ContractDiagnosticWorkflowTests(WitnessWorkflowTests):
    policies = ('contract_paired_control', 'contract_paired')
