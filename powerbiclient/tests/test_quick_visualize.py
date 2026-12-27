#!/usr/bin/env python
# coding: utf-8

# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

from pytest import mark, raises
import unittest
from unittest.mock import patch
import requests_mock
from traitlets import TraitError
from ..quick_visualize import QuickVisualize
from ..report import Report
from .. import authentication
from .utils import FakeAuth, ACCESS_TOKEN, REPORT_ID


DATASET_CREATE_CONFIG = {
    'locale': 'en-US',
    'tableSchemaList': [{'name': "Table", 'columns': [{'name': "Name", 'dataType': "Text"}]}],
    'data': [{'name': "Table", 'rows': [["test1"], ["test2"]]}]
}
QUICK_CREATE_EMBED_URL = 'https://app.powerbi.com/quickCreate'
REPORT_CREATION_MODE = 'QuickExplore'
EMBED_CONFIG = {
    'accessToken': ACCESS_TOKEN,
    'datasetCreateConfig': DATASET_CREATE_CONFIG,
}

authentication.AUTH = None

def check_if_registered(qv, event_name, callback):
    # Assert
    assert event_name in qv._registered_event_handlers.keys()
    assert qv._registered_event_handlers[event_name] == callback
    assert qv._observing_events == True

class TestQuickVisualizeConstructor:
    def test_quick_visualize_constructor(self):
        # Act
        qv = QuickVisualize(auth=ACCESS_TOKEN, dataset_create_config=DATASET_CREATE_CONFIG)

        # Assert
        assert qv._embed_config == EMBED_CONFIG
        assert qv._embedded == False


class TestComm:
    def test_sending_message(self, mock_comm):
        # Arrange
        qv = QuickVisualize(auth=ACCESS_TOKEN,
                            dataset_create_config=DATASET_CREATE_CONFIG)
        qv.comm = mock_comm

        new_height = 450
        new_width = 800

        # Act
        qv.set_size(new_height, new_width)

        # Assert that comm sends all traitlet changes to frontend
        assert mock_comm.log_send[0][1]['data']['state'] == {
            'container_height': new_height
        }
        assert mock_comm.log_send[1][1]['data']['state'] == {
            'container_width': new_width
        }

class TestUpdateEmbedConfig:
    def test_update_access_token(self):
        # Arrange
        qv = QuickVisualize(auth=ACCESS_TOKEN,
                            dataset_create_config=DATASET_CREATE_CONFIG)
        new_access_token = "new_dummy_access_token"

        # Act
        qv._update_embed_config(access_token=new_access_token)

        # Assert - only access token is updated
        assert qv._embed_config == {
            'accessToken': new_access_token,
            'datasetCreateConfig': DATASET_CREATE_CONFIG,
        }
        assert qv._embedded == False

    def test_update_dataset_create_config(self):
        # Arrange
        qv = QuickVisualize(auth=ACCESS_TOKEN,
                            dataset_create_config=DATASET_CREATE_CONFIG)
        new_dataset_create_config = {
            'locale': 'en-US',
            'tableSchemaList': [{'name': "Table", 'columns': [{'name': "new_Name", 'dataType': "Text"}]}],
            'data': [{'name': "Table", 'rows': [["new_test1"], ["new_test2"]]}]
        }

        # Act
        qv._update_embed_config(
            dataset_create_config=new_dataset_create_config)

        # Assert - only token_expiration is updated
        assert qv._embed_config == {
            'accessToken': ACCESS_TOKEN,
            'datasetCreateConfig': new_dataset_create_config,
        }
        assert qv._embedded == False


class TestChangingNewContainerSize:
    def test_change_size(self):
        # Arrange
        qv = QuickVisualize(auth=ACCESS_TOKEN,
                            dataset_create_config=DATASET_CREATE_CONFIG)

        # Act
        new_height = 500
        new_width = 900

        qv.set_size(new_height, new_width)

        # Assert
        assert qv.container_height == new_height
        assert qv.container_width == new_width

    def test_invalid_height(self):
        # Arrange
        qv = QuickVisualize(auth=ACCESS_TOKEN,
                            dataset_create_config=DATASET_CREATE_CONFIG)

        # Act + Assert
        with raises(Exception):
            qv.set_size(-1, 900)

    def test_invalid_width(self):
        # Arrange
        qv = QuickVisualize(auth=ACCESS_TOKEN,
                            dataset_create_config=DATASET_CREATE_CONFIG)

        # Act + Assert
        with raises(Exception):
            qv.set_size(500, -1)

class TestEventHandlers(unittest.TestCase):
    def test_on_api_throws_for_unsupported_event(self):
        # Arrange
        qv = QuickVisualize(auth=ACCESS_TOKEN,
                            dataset_create_config=DATASET_CREATE_CONFIG)
        event_name = 'tileClicked'

        # Act
        def tileClicked_callback():
            pass

        # Act + Assert
        with raises(Exception):
            qv.on(event_name, tileClicked_callback)

        # Assert
        assert event_name not in qv._registered_event_handlers.keys()
        assert qv._observing_events == False

    def test_off_api_throws_for_unsupported_event(self):
        # Arrange
        qv = QuickVisualize(auth=ACCESS_TOKEN,
                            dataset_create_config=DATASET_CREATE_CONFIG)
        event_name = 'tileClicked'

        # Act + Assert
        with raises(Exception):
            qv.off(event_name)

        # Assert
        assert event_name not in qv._registered_event_handlers.keys()
        assert qv._observing_events == False

    def test_setting_event_handler(self):
        # Arrange
        qv = QuickVisualize(auth=ACCESS_TOKEN,
                            dataset_create_config=DATASET_CREATE_CONFIG)
        event_name = 'loaded'

        # Act
        def loaded_callback():
            pass

        qv.on(event_name, loaded_callback)

        # Assert
        check_if_registered(qv, event_name, loaded_callback)

    def test_setting_event_handler_again(self):
        # Arrange
        qv = QuickVisualize(auth=ACCESS_TOKEN,
                            dataset_create_config=DATASET_CREATE_CONFIG)
        event_name = 'loaded'

        # Act
        def loaded_callback():
            # Dummy callback
            pass

        def loaded_callback2():
            # Dummy callback
            pass

        qv.on(event_name, loaded_callback)
        check_if_registered(qv, event_name, loaded_callback)
        qv.on(event_name, loaded_callback2)

        # Assert
        # Check new handler is registered and old one is unregistered
        check_if_registered(qv, event_name, loaded_callback2)

    def test_not_setting_event_handler(self):
        # Arrange
        qv = QuickVisualize(auth=ACCESS_TOKEN,
                            dataset_create_config=DATASET_CREATE_CONFIG)

        # Act
        # Does not set any handler

        # Assert
        assert qv._registered_event_handlers == qv.REGISTERED_EVENT_HANDLERS_DEFAULT_STATE

    def test_unsetting_event_handler(self):
        # Arrange
        qv = QuickVisualize(auth=ACCESS_TOKEN,
                            dataset_create_config=DATASET_CREATE_CONFIG)
        event_name = 'loaded'

        # Act
        def loaded_callback():
            pass

        qv.on(event_name, loaded_callback)

        # Assert
        check_if_registered(qv, event_name, loaded_callback)

        # Act
        qv.off(event_name)

        # Assert
        assert event_name not in qv._registered_event_handlers.keys()

    def test_unsetting_event_handler_without_setting(self):
        # Arrange
        qv = QuickVisualize(auth=ACCESS_TOKEN,
                            dataset_create_config=DATASET_CREATE_CONFIG)
        event_name = 'loaded'

        # Act + Assert
        qv.off(event_name)

        # Assert
        assert event_name not in qv._registered_event_handlers.keys()
        assert qv._observing_events == False


class TestSavedReport:
    def test_raw_token_widget_does_not_refresh_through_another_widgets_provider(self):
        request_url = f'https://api.powerbi.com/v1.0/myorg/reports/{REPORT_ID}'
        provider = FakeAuth('provider')
        with patch.object(authentication, 'AUTH', None), \
                requests_mock.Mocker(case_sensitive=True) as http:
            provider_qv = QuickVisualize(auth=provider, dataset_create_config=DATASET_CREATE_CONFIG)
            token_qv = QuickVisualize(auth=ACCESS_TOKEN, dataset_create_config=DATASET_CREATE_CONFIG)
            http.get(request_url, json={'embedUrl': 'https://app.powerbi.com/reportEmbed'},
                     request_headers={'Authorization': f'Bearer {ACCESS_TOKEN}'})
            token_qv.set_state({'_saved_report_id': REPORT_ID})
            saved_report = token_qv.get_saved_report()

            assert http.last_request.headers['Authorization'] == f'Bearer {ACCESS_TOKEN}'

        with raises(Exception, match='authentication context not found'):
            token_qv._token_expired = True
        with raises(Exception, match='authentication context not found'):
            saved_report._token_expired = True
        assert token_qv._embed_config['accessToken'] == ACCESS_TOKEN
        assert saved_report._embed_config['accessToken'] == ACCESS_TOKEN
        assert provider.calls == [False]

        provider_qv._token_expired = True
        assert provider_qv._embed_config['accessToken'] == 'provider_refreshed_token'
        assert provider.calls == [False, True]

    def test_provider_widget_lookups_keep_provider_token_after_set_access_token(self):
        request_url = f'https://api.powerbi.com/v1.0/myorg/reports/{REPORT_ID}'
        provider = FakeAuth('provider')
        with patch.object(authentication, 'AUTH', None), \
                requests_mock.Mocker(case_sensitive=True) as http:
            http.get(request_url, json={'embedUrl': 'https://app.powerbi.com/reportEmbed'},
                     request_headers={'Authorization': 'Bearer provider_token'})
            qv = QuickVisualize(auth=provider, dataset_create_config=DATASET_CREATE_CONFIG)

            qv.set_access_token('new_dummy_access_token')
            qv.set_state({'_saved_report_id': REPORT_ID})
            saved_report = qv.get_saved_report()

            assert qv._embed_config['accessToken'] == 'new_dummy_access_token'
            assert http.last_request.headers['Authorization'] == 'Bearer provider_token'
            assert saved_report._embed_config['accessToken'] == 'provider_token'
            assert saved_report._auth is provider

    def test_set_access_token_keeps_cached_saved_report_token(self):
        request_url = f'https://api.powerbi.com/v1.0/myorg/reports/{REPORT_ID}'
        new_access_token = 'new_dummy_access_token'
        with patch.object(authentication, 'AUTH', None), \
                requests_mock.Mocker(case_sensitive=True) as http:
            http.get(request_url, json={'embedUrl': 'https://app.powerbi.com/reportEmbed'},
                     request_headers={'Authorization': f'Bearer {ACCESS_TOKEN}'})
            qv = QuickVisualize(auth=ACCESS_TOKEN, dataset_create_config=DATASET_CREATE_CONFIG)
            qv.set_state({'_saved_report_id': REPORT_ID})
            saved_report = qv.get_saved_report()

            qv.set_access_token(new_access_token)

            assert qv.get_saved_report() is saved_report
            assert saved_report._embed_config['accessToken'] == ACCESS_TOKEN
            assert http.call_count == 1

            saved_report.set_access_token(new_access_token)
            assert qv.get_saved_report()._embed_config['accessToken'] == new_access_token

    @mark.parametrize('invalid_id', ['not-a-uuid', 123])
    def test_invalid_synced_id_preserves_saved_report(self, invalid_id):
        report_id = '01234567-89ab-cdef-0123-456789abcdef'
        request_url = f'https://api.powerbi.com/v1.0/myorg/reports/{report_id}'
        with patch.object(authentication, 'AUTH', None), \
                patch('powerbiclient.utils.DeviceCodeLoginAuthentication') as device_auth, \
                requests_mock.Mocker() as http:
            http.get(request_url, json={'embedUrl': 'https://app.powerbi.com/reportEmbed'},
                     request_headers={'Authorization': f'Bearer {ACCESS_TOKEN}'})
            qv = QuickVisualize(auth=ACCESS_TOKEN, dataset_create_config=DATASET_CREATE_CONFIG)
            qv.set_state({'_saved_report_id': report_id})
            saved_report = qv.get_saved_report()

            with raises(TraitError):
                qv.set_state({'_saved_report_id': invalid_id})

            assert qv._saved_report_id == report_id
            assert qv.get_saved_report() is saved_report
            assert http.call_count == 1
            device_auth.assert_not_called()

    def test_get_saved_report_retries_failed_lookup_with_explicit_token(self):
        old_id = '01234567-89ab-cdef-0123-456789abcdef'
        new_id = 'abcdef01-2345-6789-abcd-ef0123456789'
        old_url = f'https://api.powerbi.com/v1.0/myorg/reports/{old_id}'
        new_url = f'https://api.powerbi.com/v1.0/myorg/reports/{new_id}'
        new_embed_url = f'https://app.powerbi.com/reportEmbed?reportId={new_id}'
        new_access_token = 'new_dummy_access_token'
        with patch.object(authentication, 'AUTH', None), \
                patch('powerbiclient.utils.DeviceCodeLoginAuthentication') as device_auth, \
                requests_mock.Mocker() as http:
            http.get(old_url, json={'embedUrl': f'https://app.powerbi.com/reportEmbed?reportId={old_id}'},
                     request_headers={'Authorization': f'Bearer {ACCESS_TOKEN}'})
            http.get(new_url, [{'status_code': 503}, {'status_code': 503}, {'json': {'embedUrl': new_embed_url}}],
                     request_headers={'Authorization': f'Bearer {new_access_token}'})
            qv = QuickVisualize(auth=ACCESS_TOKEN, dataset_create_config=DATASET_CREATE_CONFIG)
            qv.set_state({'_saved_report_id': old_id})
            old_report = qv.get_saved_report()
            qv.set_access_token(new_access_token)

            with raises(Exception, match='status code 503'):
                qv.set_state({'_saved_report_id': new_id})
            with raises(Exception, match='status code 503'):
                qv.get_saved_report()

            report = qv.get_saved_report()
            assert report is not old_report
            assert report._embed_config['embedUrl'] == new_embed_url
            assert qv.get_saved_report() is report
            assert http.call_count == 4
            device_auth.assert_not_called()

    @mark.parametrize('report_id', ['not-a-uuid', '01234567-89ab-cdef-0123-456789abcdef '])
    def test_rejects_invalid_synced_id_without_request(self, report_id):
        with patch.object(authentication, 'AUTH', ACCESS_TOKEN), requests_mock.Mocker() as http:
            qv = QuickVisualize(dataset_create_config=DATASET_CREATE_CONFIG)

            with raises(TraitError, match='Saved report ID must be a UUID'):
                qv.set_state({'_saved_report_id': report_id})

            assert http.call_count == 0
            with raises(Exception, match='No saved report found'):
                qv.get_saved_report()

    def test_loads_and_clears_saved_reports(self):
        with patch.object(authentication, 'AUTH', ACCESS_TOKEN), requests_mock.Mocker(case_sensitive=True) as http:
            qv = QuickVisualize(dataset_create_config=DATASET_CREATE_CONFIG)
            for report_id in ['01234567-89ab-cdef-0123-456789abcdef', 'ABCDEF01-2345-6789-ABCD-EF0123456789']:
                request_url = f'https://api.powerbi.com/v1.0/myorg/reports/{report_id}'
                embed_url = f'https://app.powerbi.com/reportEmbed?reportId={report_id}'
                http.get(request_url, json={'embedUrl': embed_url},
                         request_headers={'Authorization': f'Bearer {ACCESS_TOKEN}'})

                qv.set_state({'_saved_report_id': report_id})

                report = qv.get_saved_report()
                assert isinstance(report, Report)
                assert report._embed_config['embedUrl'] == embed_url
                assert http.last_request.url == request_url

            qv.set_state({'_saved_report_id': ''})

            assert http.call_count == 2
            with raises(Exception, match='No saved report found'):
                qv.get_saved_report()