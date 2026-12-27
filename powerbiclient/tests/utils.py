import requests_mock
from ..authentication import AuthenticationResult
from ..report import Report

EMBED_URL = 'dummy_embed_url'
GROUP_ID = 'abcdef01-2345-4678-9abc-def012345678'
REPORT_ID = '01234567-89ab-4def-8123-456789abcdef'
DATASET_ID = 'fedcba98-7654-4321-8fed-cba987654321'
ACCESS_TOKEN = 'dummy_access_token'

def create_test_report(embedded=True, permissions=None):
    with requests_mock.Mocker() as rm:
        request_url = f"https://api.powerbi.com/v1.0/myorg/groups/{GROUP_ID}/reports/{REPORT_ID}"
        rm.get(request_url, json={ 'embedUrl': f"{EMBED_URL}/groups/{GROUP_ID}/reports/{REPORT_ID}" })
        report_mock = Report(group_id=GROUP_ID, report_id=REPORT_ID, auth=ACCESS_TOKEN, permissions=permissions)
        report_mock._embedded = embedded
        return report_mock

class FakeAuth(AuthenticationResult):
    """Authentication provider stub that issues a distinct token per refresh"""

    def __init__(self, name):
        super().__init__()
        self.name = name
        self.calls = []

    def get_access_token(self, force_refresh=False):
        self.calls.append(force_refresh)
        return f'{self.name}_refreshed_token' if force_refresh else f'{self.name}_token'
