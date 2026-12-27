#!/usr/bin/env python
# coding: utf-8

# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

from pytest import mark, raises
import requests_mock
import threading
import time
from unittest.mock import mock_open, patch

from traitlets.traitlets import TraitError
from .. import report
from .utils import create_test_report, FakeAuth, ACCESS_TOKEN, REPORT_ID, EMBED_URL, GROUP_ID, DATASET_ID

PAGE_NAME = 'dummy_page_name'
VISUAL_NAME = 'dummy_visual_name'
VISUAL_DATA = 'dummy_visual_data'
VISUAL_DATA_ROWS = 20
DEFAULT_DATA_ROWS = 10
REPORT_PAGES = ['dummy_report_pages']
PAGE_VISUALS = ['dummy_page_visuals']
REPORT_BOOKMARKS = ['dummy_report_bookmarks']
REPORT_FILTERS = ['dummy_report_filters']

class TestCommAndTraitlets:
    def test_sending_message(self, mock_comm):
        # Arrange
        report = create_test_report()
        report.comm = mock_comm

        new_height = 450
        new_width = 800

        # Act
        report.set_size(new_height, new_width)

        # Assert that comm sends all traitlet changes to frontend
        assert mock_comm.log_send[0][1]['data']['state'] == {
            'container_height': new_height
        }
        assert mock_comm.log_send[1][1]['data']['state'] == {
            'container_width': new_width
        }

    def test_export_visual_data_request_validators(self):
        # Arrange
        report = create_test_report()

        # Act + Assert
        with raises(TraitError):
            report.export_visual_data(PAGE_NAME, VISUAL_NAME, 'number')

    def test_report_filters_request_validators(self):
        # Arrange
        report = create_test_report()

        # Act + Assert
        with raises(TraitError):
            report.update_filters('filter')

    def test_embed_config_validators(self):
        # Arrange
        report = None

        # Act + Assert
        with raises(TraitError):
            report = create_test_report(permissions="INVALID_PERMISSIONS")

        assert report is None


class TestReportConstructor:
    def test_report_constructor(self):
        # Act
        report = create_test_report(embedded=False)

        # Assert
        assert report._embed_config == {
            'type': 'report',
            'accessToken': ACCESS_TOKEN,
            'embedUrl': f"{EMBED_URL}/groups/{GROUP_ID}/reports/{REPORT_ID}",
            'tokenType': 0,
            'viewMode': 0,
            'permissions': None,
            'datasetId': None
        }
        assert report._embedded == False

    def test_create_mode_with_uuid_ids(self):
        request_url = f"https://api.powerbi.com/v1.0/myorg/groups/{GROUP_ID}/datasets/{DATASET_ID}"
        with requests_mock.Mocker(case_sensitive=True) as http:
            http.get(request_url, json={'createReportEmbedURL': EMBED_URL},
                     request_headers={'Authorization': f'Bearer {ACCESS_TOKEN}'})

            created = report.Report(group_id=GROUP_ID, dataset_id=DATASET_ID, auth=ACCESS_TOKEN,
                                    view_mode=report.EmbedMode.CREATE.value)

            assert http.call_count == 1
            assert http.last_request.url == request_url
            assert created._embed_config['embedUrl'] == EMBED_URL

    @mark.parametrize('kwargs', [
        {'report_id': 'not-a-uuid'},
        {'report_id': f'{REPORT_ID} '},
        {'report_id': 123},
        {'report_id': 0},
        {'report_id': False},
        {'report_id': []},
        {'report_id': REPORT_ID, 'group_id': 'not-a-uuid'},
        {'report_id': REPORT_ID, 'group_id': ''},
        {'dataset_id': 'not-a-uuid', 'view_mode': 2},
        {'dataset_id': 0, 'view_mode': 2},
        {'dataset_id': False, 'view_mode': 2},
        {'dataset_id': [], 'view_mode': 2},
        {'dataset_id': DATASET_ID, 'group_id': 'not-a-uuid', 'view_mode': 2},
    ])
    def test_rejects_non_uuid_ids_without_request(self, kwargs):
        with requests_mock.Mocker() as http, \
                patch.object(report, 'get_access_token_details') as get_token:
            with raises(ValueError, match='must be a UUID'):
                report.Report(auth=ACCESS_TOKEN, **kwargs)

            assert http.call_count == 0
            get_token.assert_not_called()

    @mark.parametrize('kwargs, message', [
        ({}, 'Report Id is required'),
        ({'report_id': None}, 'Report Id is required'),
        ({'report_id': ''}, 'Report Id is required'),
        ({'view_mode': 2}, 'Dataset Id is required'),
        ({'dataset_id': None, 'view_mode': 2}, 'Dataset Id is required'),
        ({'dataset_id': '', 'view_mode': 2}, 'Dataset Id is required'),
    ])
    def test_missing_id_raises_before_auth(self, kwargs, message):
        with requests_mock.Mocker() as http, \
                patch.object(report, 'get_access_token_details', side_effect=Exception('auth failed')) as get_token:
            with raises(Exception) as error:
                report.Report(auth=ACCESS_TOKEN, **kwargs)

            assert type(error.value) is Exception
            assert str(error.value) == message
            assert http.call_count == 0
            get_token.assert_not_called()


class TestTokenRefresh:
    def test_raw_token_report_does_not_refresh_through_another_reports_provider(self):
        request_url = f"https://api.powerbi.com/v1.0/myorg/groups/{GROUP_ID}/reports/{REPORT_ID}"
        provider = FakeAuth('provider')
        with patch('powerbiclient.authentication.AUTH', None), \
                requests_mock.Mocker(case_sensitive=True) as http:
            http.get(request_url, json={'embedUrl': EMBED_URL},
                     request_headers={'Authorization': 'Bearer provider_token'})
            provider_report = report.Report(group_id=GROUP_ID, report_id=REPORT_ID, auth=provider)
            http.get(request_url, json={'embedUrl': EMBED_URL},
                     request_headers={'Authorization': f'Bearer {ACCESS_TOKEN}'})
            token_report = report.Report(group_id=GROUP_ID, report_id=REPORT_ID, auth=ACCESS_TOKEN)

            assert [r.headers['Authorization'] for r in http.request_history] == [
                'Bearer provider_token', f'Bearer {ACCESS_TOKEN}']

        with raises(Exception, match='authentication context not found'):
            token_report._token_expired = True
        assert token_report._embed_config['accessToken'] == ACCESS_TOKEN
        assert provider.calls == [False]

        provider_report._token_expired = True
        assert provider_report._embed_config['accessToken'] == 'provider_refreshed_token'
        assert provider.calls == [False, True]

    @mark.parametrize('auth', [ACCESS_TOKEN, FakeAuth('provider')])
    def test_class_argument_does_not_store_shared_provider(self, auth):
        with patch('powerbiclient.authentication.AUTH', None):
            report.get_access_token_details(powerbi_widget=report.Report, auth=auth)

        assert report.Report._auth is None


class TestSettingNewEmbedConfig:
    def test_set_embed_config(self):
        # Arrange
        report = create_test_report()

        new_access_token = "new_dummy_access_token"
        new_embed_url = 'new_dummy_embed_url'

        # Act
        report._set_embed_config(access_token=new_access_token, embed_url=new_embed_url, view_mode=report._embed_config['viewMode'], permissions=report._embed_config['permissions'], dataset_id=report._embed_config['datasetId'])

        # Assert
        assert report._embed_config == {
            'type': 'report',
            'accessToken': new_access_token,
            'embedUrl': new_embed_url,
            'tokenType': 0,
            'viewMode': 0,
            'permissions': None,
            'datasetId': None
        }
        assert report._embedded == False


class TestChangingNewReportSize:
    def test_change_size(self):
        report = create_test_report()

        new_height = 500
        new_width = 900

        report.set_size(new_height, new_width)

        # Assert traitlets are updated
        assert report.container_height == new_height
        assert report.container_width == new_width


class TestEventHandlers:
    def test_throws_for_invalid_event(self):
        # Arrange
        report = create_test_report()
        event_name = 'tileClicked'

        # Act
        def tileClicked_callback():
            pass

        # Act + Assert
        with raises(Exception):
            report.on(event_name, tileClicked_callback)

        # Assert
        assert event_name not in report._registered_event_handlers.keys()
        assert report._observing_events == False

    def test_throws_for_unsupported_event(self):
        # Arrange
        report = create_test_report()
        event_name = 'saved'

        # Act
        def saved_callback():
            pass

        # Act + Assert
        with raises(Exception):
            report.on(event_name, saved_callback)

        # Assert
        assert event_name not in report._registered_event_handlers.keys()
        assert report._observing_events == False

    def test_setting_event_handler(self):
        # Arrange
        report = create_test_report()
        event_name = 'loaded'

        # Act
        def loaded_callback():
            pass

        report.on(event_name, loaded_callback)

        # Assert
        assert event_name in report._registered_event_handlers.keys()
        assert report._registered_event_handlers[event_name] == loaded_callback
        assert report._observing_events == True

    def test_setting_event_handler_again(self):
        # Arrange
        report = create_test_report()
        event_name = 'loaded'

        # Act
        def loaded_callback():
            # Dummy callback
            pass

        def loaded_callback2():
            # Dummy callback
            pass

        report.on(event_name, loaded_callback)
        report.on(event_name, loaded_callback2)

        # Assert
        assert event_name in report._registered_event_handlers.keys()
        # Check new handler is registered and old one is unregistered
        assert report._registered_event_handlers[event_name] == loaded_callback2
        assert report._observing_events == True

    def test_not_setting_event_handler(self):
        # Arrange
        report = create_test_report()

        # Act
        # Does not set any handler

        # Assert
        assert 'loaded' not in report._registered_event_handlers

    def test_unsetting_event_handler(self):
        # Arrange
        report = create_test_report()
        event_name = 'loaded'

        # Act
        def loaded_callback():
            pass

        report.on(event_name, loaded_callback)

        # Assert
        assert event_name in report._registered_event_handlers.keys()
        assert report._registered_event_handlers[event_name] == loaded_callback
        assert report._observing_events == True

        # Act
        report.off(event_name)

        # Assert
        assert event_name not in report._registered_event_handlers.keys()


class TestExportData:
    def test_throws_when_not_embedded(self):
        # Arrange
        report = create_test_report(embedded=False)

        # Act + Assert
        with raises(Exception):
            report.export_visual_data('page', 'visual')

    def test_returned_data(self):
        # Arrange
        report = create_test_report()
        # Data sent by frontend (Setting this upfront will prevent extract_data from waiting for data)
        report._visual_data = VISUAL_DATA

        # Act
        returned_data = report.export_visual_data(
            PAGE_NAME, VISUAL_NAME, VISUAL_DATA_ROWS)

        # Assert
        assert returned_data == VISUAL_DATA
        assert report._export_visual_data_request == report.EXPORT_VISUAL_DATA_REQUEST_DEFAULT_STATE
        assert report._visual_data == report.VISUAL_DATA_DEFAULT_STATE


class TestGetPages:
    def test_throws_when_not_embedded(self):
        # Arrange
        report = create_test_report(embedded=False)

        # Act + Assert
        with raises(Exception):
            report.get_pages()

    def test_returned_data(self):
        # Arrange
        report = create_test_report()
        # Data sent by frontend (Setting this upfront will prevent get_pages from waiting for list of pages)
        report._report_pages = REPORT_PAGES

        # Act
        returned_pages = report.get_pages()

        # Assert
        assert returned_pages == REPORT_PAGES
        assert report._get_pages_request == report.GET_PAGES_REQUEST_DEFAULT_STATE
        assert report._report_pages == report.REPORT_PAGES_DEFAULT_STATE


class TestGetVisuals:
    def test_throws_when_not_embedded(self):
        # Arrange
        report = create_test_report(embedded=False)

        # Act + Assert
        with raises(Exception):
            report.get_visuals('page')

    def test_returned_data(self):
        # Arrange
        report = create_test_report()
        # Data sent by frontend (Setting this upfront will prevent get_pages from waiting for list of pages)
        report._page_visuals = PAGE_VISUALS

        # Act
        returned_visuals = report.visuals_on_page(PAGE_NAME)

        # Assert
        assert returned_visuals == PAGE_VISUALS
        assert report._get_visuals_page_name == report.GET_VISUALS_DEFAULT_PAGE_NAME
        assert report._page_visuals == report.PAGE_VISUALS_DEFAULT_STATE


class TestGetBookmarks:
    def test_throws_when_not_embedded(self):
        # Arrange
        report = create_test_report(embedded=False)

        # Act + Assert
        with raises(Exception):
            report.get_bookmarks()

    def test_returned_data(self):
        # Arrange
        report = create_test_report()

        # Data sent by frontend (Setting this upfront will prevent get_bookmarks from waiting for list of bookmarks)
        report._report_bookmarks = REPORT_BOOKMARKS

        # Act
        returned_bookmarks = report.get_bookmarks()

        # Assert
        assert returned_bookmarks == REPORT_BOOKMARKS
        assert report._get_bookmarks_request == report.GET_BOOKMARKS_REQUEST_DEFAULT_STATE
        assert report._report_bookmarks == report.REPORT_BOOKMARKS_DEFAULT_STATE


class TestGetFilters:
    def test_throws_when_not_embedded(self):
        # Arrange
        report = create_test_report(embedded=False)

        # Act + Assert
        with raises(Exception):
            report.get_filters()


    @patch(report.__name__+'.get_ipython')
    @patch(report.__name__+'.ui_events', mock_open())
    def test_returned_data(self, get_ipython_mock):
        get_ipython_mock.return_value = True

        def front_end_mock():
            # Dummy delay to mock front-end
            time.sleep(0.5)

            report._report_filters = REPORT_FILTERS
            report._get_filters_request = False

        # Arrange
        report = create_test_report()

        front_end_mock_thread = threading.Thread(target=front_end_mock)

        # Act
        front_end_mock_thread.start()

        # Assert
        assert report.get_filters() == REPORT_FILTERS
        assert report._get_filters_request == report.GET_FILTERS_REQUEST_DEFAULT_STATE
        assert report._report_filters == report.REPORT_FILTERS_DEFAULT_STATE
