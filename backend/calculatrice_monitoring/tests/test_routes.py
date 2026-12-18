import json
from io import BytesIO
from pathlib import Path
from typing import Optional

import pytest
from flask import url_for
from flask_login import logout_user
from geonature.utils.env import db
from pypnusershub.tests.utils import set_logged_user
from sqlalchemy import select
from werkzeug.datastructures import Headers

from calculatrice_monitoring.blueprint import (
    REFERENCE_TABLE_MAX_FILE_SIZE,
    REFERENCE_TABLE_MAX_VALUE_LENGTH,
)
from calculatrice_monitoring.eval import VisualizationErrorType
from calculatrice_monitoring.models import (
    Indicator,
    ReferenceTable,
    VizBlockConfig,
    VizBlockScope,
    VizBlockType,
)


class TestGetIndicators:
    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_get_indicators(self, client, users, protocol_with_indicators):
        set_logged_user(client, users["gestionnaire"])
        id_protocol = protocol_with_indicators["protocol"].id_module
        response = client.get(url_for("calculatrice.get_indicators", id_protocol=id_protocol))
        assert response.status_code == 200
        expected_names = ["Another Test Indicator", "Test Indicator", "Yet Another Test Indicator"]
        assert [indic["name"] for indic in response.json] == expected_names
        assert "description" in response.json[0]["description"]

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_get_empty_indicator_list(self, client, users, protocol):
        set_logged_user(client, users["gestionnaire"])
        id_protocol = protocol.id_module
        response = client.get(url_for("calculatrice.get_indicators", id_protocol=id_protocol))
        assert response.status_code == 200
        assert response.json == []

    def test_error_endpoint_requires_login(self, client):
        logout_user()
        response = client.get(url_for("calculatrice.get_indicators", id_protocol="12345"))
        assert response.status_code == 401

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_error_protocol_param_is_required(self, users, client):
        set_logged_user(client, users["gestionnaire"])
        response = client.get(url_for("calculatrice.get_indicators"))
        assert response.status_code == 400
        assert response.text == "Query parameter `id_protocol` is required"

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_error_protocol_param_must_cast_to_integer(self, client, users):
        set_logged_user(client, users["gestionnaire"])
        response = client.get(url_for("calculatrice.get_indicators", id_protocol="foo"))
        assert response.status_code == 400
        assert response.text == "param `id_protocol` should be an integer, foo received"

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_error_target_protocol_must_exist(self, client, users):
        set_logged_user(client, users["gestionnaire"])
        response = client.get(url_for("calculatrice.get_indicators", id_protocol="12345"))
        assert response.status_code == 404
        assert response.json["description"] == "protocol 12345 does not exist"

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_error_endpoint_requires_read_permission(self, client, users):
        set_logged_user(client, users["public"])
        response = client.get(url_for("calculatrice.get_indicators", id_protocol="12345"))
        assert response.status_code == 403


class TestGetIndicator:
    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_get_indicator(self, client, users, protocol_with_indicators):
        set_logged_user(client, users["gestionnaire"])
        indicator = protocol_with_indicators["indicators"][0]
        response = client.get(
            url_for("calculatrice.get_indicator", indicator_id=indicator.id_indicator)
        )
        assert response.status_code == 200
        assert response.json["name"] == indicator.name

    @pytest.mark.usefixtures("calculatrice_permissions", "users")
    def test_get_indicator_login_required_error(self, client, protocol_with_indicators):
        logout_user()
        indicator = protocol_with_indicators["indicators"][0]
        response = client.get(
            url_for("calculatrice.get_indicator", indicator_id=indicator.id_indicator)
        )
        assert response.status_code == 401

    @pytest.mark.usefixtures("calculatrice_permissions", "protocol_with_indicators")
    def test_get_indicator_not_found_error(self, client, users):
        set_logged_user(client, users["gestionnaire"])
        response = client.get(url_for("calculatrice.get_indicator", indicator_id=12345))
        assert response.status_code == 404


class TestGetProtocols:
    def test_error_endpoint_requires_login(self, client):
        logout_user()
        response = client.get(url_for("calculatrice.get_protocols"))
        assert response.status_code == 401

    @pytest.mark.usefixtures("protocols", "calculatrice_permissions")
    def test_get_protocols(self, client, users):
        set_logged_user(client, users["gestionnaire"])
        response = client.get(url_for("calculatrice.get_protocols"))
        assert response.status_code == 200
        expected_labels = [
            "MhéO Amphibiens (test)",
            "MhéO Flore (test)",
            "MhéO Odonate (test)",
        ]
        assert [protocol["label"] for protocol in response.json] == expected_labels

    @pytest.mark.usefixtures("indicators", "calculatrice_permissions")
    def test_get_protocols_with_indicators_only(self, client, users):
        set_logged_user(client, users["gestionnaire"])
        response = client.get(url_for("calculatrice.get_protocols", with_indicators_only=True))
        assert response.status_code == 200
        expected_labels = ["MhéO Flore (test)", "MhéO Odonate (test)"]
        assert [protocol["label"] for protocol in response.json] == expected_labels

    @pytest.mark.usefixtures("protocols", "calculatrice_permissions")
    def test_get_protocols_as_admin(self, client, users):
        set_logged_user(client, users["admin"])
        response = client.get(url_for("calculatrice.get_protocols"))
        assert response.status_code == 200
        # FIXME: for now protocol name "Pedologie" without accented characters because of a bug
        # in the pre-populated database used for the CI. Names can be fixed on upgrading
        # to the next pre-populated db docker image.
        # See: https://github.com/PnX-SI/geonature_db/issues/4
        expected_labels = [
            "MhéO Amphibiens (test)",
            "MhéO Flore (test)",
            "MhéO Odonate (test)",
            "MhéO Pedologie (test)",
            "MhéO Piézométrie (test)",
        ]
        assert [protocol["label"] for protocol in response.json] == expected_labels

    @pytest.mark.usefixtures("protocols", "calculatrice_permissions")
    def test_get_protocols_without_any_permission(self, client, users):
        set_logged_user(client, users["public"])
        response = client.get(url_for("calculatrice.get_protocols"))
        assert response.status_code == 200
        assert response.json == []


class TestGetProtocol:
    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_get_protocol(self, client, users, flore_protocol):
        set_logged_user(client, users["gestionnaire"])
        response = client.get(
            url_for("calculatrice.get_protocol", protocol_id=flore_protocol.id_module)
        )
        assert response.status_code == 200
        assert response.json["code"] == flore_protocol.module_code

    @pytest.mark.usefixtures("calculatrice_permissions", "users")
    def test_get_protocol_login_required_error(self, client, flore_protocol):
        logout_user()
        response = client.get(
            url_for("calculatrice.get_protocol", protocol_id=flore_protocol.id_module)
        )
        assert response.status_code == 401

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_get_protocol_needs_permission_error(self, client, users, flore_protocol):
        set_logged_user(client, users["public"])
        response = client.get(
            url_for("calculatrice.get_protocol", protocol_id=flore_protocol.id_module)
        )
        assert response.status_code == 403

    @pytest.mark.usefixtures("calculatrice_permissions", "protocols")
    def test_get_protocol_not_found_error(self, client, users):
        set_logged_user(client, users["gestionnaire"])
        response = client.get(url_for("calculatrice.get_protocol", protocol_id=12345))
        assert response.status_code == 404


class TestGetProtocolProperties:
    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_get_protocol_properties(self, client, users, protocols):
        set_logged_user(client, users["gestionnaire"])
        flore_protocol = protocols["mheo_flore_test"]
        response = client.get(
            url_for("calculatrice.get_protocol_properties", protocol_id=flore_protocol.id_module)
        )
        assert response.status_code == 200
        for scope in ["observation", "site", "visit", "sites_group"]:
            assert scope in response.json
        assert "bassin_versant" in response.json["sites_group"]
        assert "superficie_mètres_carrés" in response.json["site"]
        assert "diffusion_mesure" in response.json["visit"]
        assert "durée_secondes" in response.json["visit"]
        assert "abondance" in response.json["observation"]
        assert "récolte" in response.json["observation"]

    @pytest.mark.usefixtures("calculatrice_permissions", "users")
    def test_get_protocol_properties_login_required_error(self, client, protocols):
        logout_user()
        flore_protocol = protocols["mheo_flore_test"]
        response = client.get(
            url_for("calculatrice.get_protocol_properties", protocol_id=flore_protocol.id_module)
        )
        assert response.status_code == 401

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_get_protocol_properties_needs_permission_error(self, client, users, protocols):
        set_logged_user(client, users["public"])
        flore_protocol = protocols["mheo_flore_test"]
        response = client.get(
            url_for("calculatrice.get_protocol_properties", protocol_id=flore_protocol.id_module)
        )
        assert response.status_code == 403

    @pytest.mark.usefixtures("calculatrice_permissions", "protocols")
    def test_get_protocol_properties_not_found_error(self, client, users):
        set_logged_user(client, users["gestionnaire"])
        response = client.get(url_for("calculatrice.get_protocol_properties", protocol_id=12345))
        assert response.status_code == 404


def test_monitoring_objects_fixture(monitoring_objects):
    assert len(monitoring_objects["sites_groups"]) == 1
    assert len(monitoring_objects["sites"]) == 5
    assert len(monitoring_objects["visits"]) == 5
    assert len(monitoring_objects["observations"]) == 39


def test_more_monitoring_objects_fixture(more_monitoring_objects):
    assert len(more_monitoring_objects["sites_groups"]) == 2
    assert len(more_monitoring_objects["sites"]) == 8
    assert len(more_monitoring_objects["visits"]) == 13
    assert len(more_monitoring_objects["observations"]) == 56


def test_indicators_fixture(indicators):
    assert len(indicators) == 5


class TestCreateIndicator:
    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_create_indicator(self, client, users, protocol, reference_tables):
        reftable_id = reference_tables["indices_he"].id_reference_table
        set_logged_user(client, users["admin"])
        payload = {
            "name": "New Indicator",
            "description": "A brand new indicator.",
            "protocolId": protocol.id_module,
            "referenceTableIds": [reftable_id],
        }
        response = client.post(url_for("calculatrice.create_indicator"), json=payload)
        assert response.status_code == 201
        assert response.json["name"] == "New Indicator"
        assert response.json["protocolId"] == protocol.id_module

        created = db.session.get(Indicator, response.json["id"])
        assert created is not None
        assert created.name == "New Indicator"
        assert created.description == "A brand new indicator."
        assert created.id_protocol == protocol.id_module
        assert len(created.reference_tables) == 1
        assert reftable_id in [rt.id_reference_table for rt in created.reference_tables]

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_create_indicator_without_description(self, client, users, protocol):
        set_logged_user(client, users["admin"])
        payload = {"name": "No Description", "protocolId": protocol.id_module}
        response = client.post(url_for("calculatrice.create_indicator"), json=payload)
        assert response.status_code == 201
        created = db.session.get(Indicator, response.json["id"])
        assert created.description == ""

    @pytest.mark.usefixtures("calculatrice_permissions", "users")
    def test_create_indicator_login_required_error(self, client):
        logout_user()
        response = client.post(
            url_for("calculatrice.create_indicator"), json={"name": "x", "protocolId": 1}
        )
        assert response.status_code == 401

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_create_indicator_needs_create_permission_error(self, client, users, protocol):
        set_logged_user(client, users["gestionnaire"])
        payload = {"name": "Forbidden", "protocolId": protocol.id_module}
        response = client.post(url_for("calculatrice.create_indicator"), json=payload)
        assert response.status_code == 403

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_create_indicator_missing_name_error(self, client, users, protocol):
        set_logged_user(client, users["admin"])
        response = client.post(
            url_for("calculatrice.create_indicator"), json={"protocolId": protocol.id_module}
        )
        assert response.status_code == 400
        assert "name" in response.json

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_create_indicator_missing_protocol_error(self, client, users):
        set_logged_user(client, users["admin"])
        response = client.post(
            url_for("calculatrice.create_indicator"), json={"name": "No Protocol"}
        )
        assert response.status_code == 400
        assert "protocolId" in response.json

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_create_indicator_unknown_protocol_error(self, client, users):
        set_logged_user(client, users["admin"])
        response = client.post(
            url_for("calculatrice.create_indicator"),
            json={"name": "Unknown protocol", "protocolId": 12345},
        )
        assert response.status_code == 400
        assert "protocolId" in response.json

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_create_indicator_unknown_field_error(self, client, users, protocol):
        set_logged_user(client, users["admin"])
        payload = {
            "name": "With Code",
            "protocolId": protocol.id_module,
            "sourceCode": "some_code = 1",
        }
        response = client.post(url_for("calculatrice.create_indicator"), json=payload)
        assert response.status_code == 400
        assert "sourceCode" in response.json

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_create_indicator_rejects_inactive_reference_table(
        self, client, users, protocol, reference_tables
    ):
        reftable = reference_tables["indices_he"]
        with db.session.begin_nested():
            reftable.active = False
        set_logged_user(client, users["admin"])
        payload = {
            "name": "New Indicator",
            "protocolId": protocol.id_module,
            "referenceTableIds": [reftable.id_reference_table],
        }
        response = client.post(url_for("calculatrice.create_indicator"), json=payload)
        assert response.status_code == 400
        assert "referenceTableIds" in response.json
        assert db.session.execute(select(Indicator).filter_by(name="New Indicator")).first() is None


class TestEditIndicator:
    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_indicator(self, client, users, protocols):
        set_logged_user(client, users["admin"])
        original_protocol = protocols["mheo_odonate_test"]
        update_protocol = protocols["mheo_flore_test"]
        with db.session.begin_nested():
            indicator = Indicator(
                name="An indicator",
                id_protocol=original_protocol.id_module,
                description="Description of the indicator",
            )
            db.session.add(indicator)

        payload = {
            "name": "Updated Indicator",
            "description": "An updated description",
            "protocolId": update_protocol.id_module,
        }
        response = client.put(
            url_for("calculatrice.edit_indicator", indicator_id=indicator.id_indicator),
            json=payload,
        )

        assert response.status_code == 200
        assert response.json["name"] == "Updated Indicator"
        assert response.json["description"] == "An updated description"
        assert response.json["protocolId"] == update_protocol.id_module

        assert indicator.name == "Updated Indicator"
        assert indicator.description == "An updated description"
        assert indicator.id_protocol == update_protocol.id_module

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_indicator_without_description(self, client, users, protocol_with_indicators):
        set_logged_user(client, users["admin"])
        indicator = protocol_with_indicators["indicators"][0]
        protocol_id = protocol_with_indicators["protocol"].id_module
        payload = {"name": "No Description", "protocolId": protocol_id}
        response = client.put(
            url_for("calculatrice.edit_indicator", indicator_id=indicator.id_indicator),
            json=payload,
        )
        assert response.status_code == 200
        assert response.json["description"] == ""
        assert indicator.description == ""

    @pytest.mark.usefixtures("calculatrice_permissions", "users")
    def test_edit_indicator_login_required_error(self, client, protocol_with_indicators):
        logout_user()
        indicator = protocol_with_indicators["indicators"][0]
        response = client.put(
            url_for("calculatrice.edit_indicator", indicator_id=indicator.id_indicator),
            json={"name": "x", "protocolId": 1},
        )
        assert response.status_code == 401

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_indicator_needs_update_permission_error(
        self, client, users, protocol_with_indicators
    ):
        set_logged_user(client, users["gestionnaire"])
        indicator = protocol_with_indicators["indicators"][0]
        protocol_id = protocol_with_indicators["protocol"].id_module
        payload = {"name": "Forbidden", "protocolId": protocol_id}
        response = client.put(
            url_for("calculatrice.edit_indicator", indicator_id=indicator.id_indicator),
            json=payload,
        )
        assert response.status_code == 403

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_indicator_not_found_error(self, client, users):
        set_logged_user(client, users["admin"])
        response = client.put(
            url_for("calculatrice.edit_indicator", indicator_id=12345),
            json={"name": "x", "protocolId": 1},
        )
        assert response.status_code == 404

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_indicator_missing_name_error(self, client, users, protocol_with_indicators):
        set_logged_user(client, users["admin"])
        indicator = protocol_with_indicators["indicators"][0]
        protocol_id = protocol_with_indicators["protocol"].id_module
        response = client.put(
            url_for("calculatrice.edit_indicator", indicator_id=indicator.id_indicator),
            json={"protocolId": protocol_id},
        )
        assert response.status_code == 400
        assert "name" in response.json

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_indicator_missing_protocol_error(self, client, users, protocol_with_indicators):
        set_logged_user(client, users["admin"])
        indicator = protocol_with_indicators["indicators"][0]
        response = client.put(
            url_for("calculatrice.edit_indicator", indicator_id=indicator.id_indicator),
            json={"name": "No Protocol"},
        )
        assert response.status_code == 400
        assert "protocolId" in response.json

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_indicator_unknown_protocol_error(self, client, users, protocol_with_indicators):
        set_logged_user(client, users["admin"])
        indicator = protocol_with_indicators["indicators"][0]
        response = client.put(
            url_for("calculatrice.edit_indicator", indicator_id=indicator.id_indicator),
            json={"name": "Unknown protocol", "protocolId": 12345},
        )
        assert response.status_code == 400
        assert "protocolId" in response.json

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_indicator_unknown_field_error(self, client, users, protocol_with_indicators):
        set_logged_user(client, users["admin"])
        indicator = protocol_with_indicators["indicators"][0]
        protocol_id = protocol_with_indicators["protocol"].id_module
        payload = {
            "name": "With Code",
            "protocolId": protocol_id,
            "sourceCode": "some_code = 1",
        }
        response = client.put(
            url_for("calculatrice.edit_indicator", indicator_id=indicator.id_indicator),
            json=payload,
        )
        assert response.status_code == 400
        assert "sourceCode" in response.json

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_indicator_rejects_newly_attached_inactive_reference_table(
        self, client, users, protocol_with_indicators, reference_tables
    ):
        indicator = protocol_with_indicators["indicators"][0]
        protocol_id = protocol_with_indicators["protocol"].id_module
        reftable = reference_tables["indices_he"]
        with db.session.begin_nested():
            reftable.active = False
        set_logged_user(client, users["admin"])
        payload = {
            "name": indicator.name,
            "protocolId": protocol_id,
            "referenceTableIds": [reftable.id_reference_table],
        }
        response = client.put(
            url_for("calculatrice.edit_indicator", indicator_id=indicator.id_indicator),
            json=payload,
        )
        assert response.status_code == 400
        assert "referenceTableIds" in response.json
        db.session.refresh(indicator)
        assert indicator.reference_tables == []

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_indicator_keeps_already_attached_inactive_reference_table(
        self, client, users, protocol_with_indicators, reference_tables
    ):
        indicator = protocol_with_indicators["indicators"][0]
        protocol_id = protocol_with_indicators["protocol"].id_module
        reftable = reference_tables["indices_he"]
        with db.session.begin_nested():
            indicator.reference_tables = [reftable]
            reftable.active = False
        set_logged_user(client, users["admin"])
        payload = {
            "name": "Renamed indicator",
            "protocolId": protocol_id,
            "referenceTableIds": [reftable.id_reference_table],
        }
        response = client.put(
            url_for("calculatrice.edit_indicator", indicator_id=indicator.id_indicator),
            json=payload,
        )
        assert response.status_code == 200
        db.session.refresh(indicator)
        assert [rt.id_reference_table for rt in indicator.reference_tables] == [
            reftable.id_reference_table
        ]

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_indicator_can_explicitly_remove_inactive_reference_table(
        self, client, users, protocol_with_indicators, reference_tables
    ):
        indicator = protocol_with_indicators["indicators"][0]
        protocol_id = protocol_with_indicators["protocol"].id_module
        reftable = reference_tables["indices_he"]
        with db.session.begin_nested():
            indicator.reference_tables = [reftable]
            reftable.active = False
        set_logged_user(client, users["admin"])
        payload = {
            "name": "Renamed indicator",
            "protocolId": protocol_id,
            "referenceTableIds": [],
        }
        response = client.put(
            url_for("calculatrice.edit_indicator", indicator_id=indicator.id_indicator),
            json=payload,
        )
        assert response.status_code == 200
        db.session.refresh(indicator)
        assert indicator.reference_tables == []


class TestGetIndicatorVisualization:
    @staticmethod
    def _get_sites_group(monitoring_objects, group_name="Étang de Botte"):
        return [
            group
            for group in monitoring_objects["sites_groups"]
            if group.sites_group_name == group_name
        ][0]

    @pytest.mark.usefixtures(
        "calculatrice_permissions",
        "more_monitoring_objects",
        "i02_abondance_viz_blocks",
    )
    def test_get_indicator_visualization(self, client, users, monitoring_objects, indicators):
        i02_abondance = indicators["i02_abondance"]
        set_logged_user(client, users["admin"])
        sites_group = self._get_sites_group(monitoring_objects)
        response = client.post(
            url_for(
                "calculatrice.get_indicator_visualization", indicator_id=i02_abondance.id_indicator
            ),
            data={
                "sites_group_id": sites_group.id_sites_group,
                "campaigns": [{"start_date": "2023-01-01", "end_date": "2023-12-31"}],
                "viz_type": "campaign",
            },
        )
        assert response.status_code == 200
        viz_blocks = response.json["vizBlocks"]
        assert len(viz_blocks) == 4
        scalar_viz_block = viz_blocks[0]
        assert scalar_viz_block["data"]["figure"] == "6.50"
        barchart_viz_block = viz_blocks[1]
        assert barchart_viz_block["data"]["datasets"][0]["data"] == [
            "8.79",
            "7.18",
            "5.68",
            "6.50",
            "5.40",
        ]
        linechart_viz_block = viz_blocks[2]
        assert linechart_viz_block["data"]["datasets"][0]["data"] == [
            "8.79",
            "7.18",
            "5.68",
            "6.50",
            "5.40",
        ]
        table_viz_block = viz_blocks[3]
        table_data = table_viz_block["data"]
        assert table_data["headers"] == ["", "Moyenne HE par quadrat"]
        assert table_data["rows"][0] == ["Transect 1 Quadrat 1", "8.79"]

    @pytest.mark.usefixtures(
        "calculatrice_permissions",
        "monitoring_objects",
        "i02_abondance_viz_blocks",
    )
    def test_get_indicator_visualization_with_another_sites_group(
        self, client, users, more_monitoring_objects, indicators
    ):
        i02_abondance = indicators["i02_abondance"]
        set_logged_user(client, users["admin"])
        sites_group = self._get_sites_group(more_monitoring_objects, "Étang des Marchandons")
        response = client.post(
            url_for(
                "calculatrice.get_indicator_visualization", indicator_id=i02_abondance.id_indicator
            ),
            data={
                "sites_group_id": sites_group.id_sites_group,
                "campaigns": [{"start_date": "2023-01-01", "end_date": "2023-12-31"}],
                "viz_type": "campaign",
            },
        )
        assert response.status_code == 200
        viz_blocks = response.json["vizBlocks"]
        assert len(viz_blocks) == 4
        scalar_viz_block = viz_blocks[0]
        assert scalar_viz_block["data"]["figure"] == "7.83"
        barchart_viz_block = viz_blocks[1]
        assert barchart_viz_block["data"]["datasets"][0]["data"] == [
            "8.86",
            "5.00",
            "7.83",
        ]
        linechart_viz_block = viz_blocks[2]
        assert linechart_viz_block["data"]["datasets"][0]["data"] == [
            "8.86",
            "5.00",
            "7.83",
        ]
        table_viz_block = viz_blocks[3]
        table_data = table_viz_block["data"]
        assert table_data["headers"] == ["", "Moyenne HE par quadrat"]
        assert table_data["rows"][0] == ["Quadrat 1", "8.86"]

    @pytest.mark.usefixtures(
        "calculatrice_permissions",
        "more_monitoring_objects",
    )
    def test_get_visualization_of_dummy_indicator_to_test_visits_in_context(
        self, client, users, monitoring_objects, protocols
    ):
        flore_protocol = protocols["mheo_flore_test"]
        with db.session.begin_nested():
            indicator = Indicator(
                name="dummy indicator testing the context",
                id_protocol=flore_protocol.id_module,
                source_code="""
moy_durée = gn_mean(visites.durée_secondes)
                """,
            )
            db.session.add(indicator)

            scalar_block = VizBlockConfig(
                indicator=indicator,
                title="Moyenne durées visites",
                type=VizBlockType.scalar,
                params={
                    "variable": "moy_durée",
                },
            )
            db.session.add(scalar_block)

        set_logged_user(client, users["admin"])
        sites_group = self._get_sites_group(monitoring_objects)
        response = client.post(
            url_for(
                "calculatrice.get_indicator_visualization", indicator_id=indicator.id_indicator
            ),
            data={
                "sites_group_id": sites_group.id_sites_group,
                "campaigns": [{"start_date": "2023-01-01", "end_date": "2023-12-31"}],
                "viz_type": "campaign",
            },
        )
        assert response.status_code == 200
        viz_blocks = response.json["vizBlocks"]
        assert len(viz_blocks) == 1
        scalar_viz_block = viz_blocks[0]
        assert scalar_viz_block["data"]["figure"] == "576.00"

    @pytest.mark.usefixtures(
        "calculatrice_permissions",
        "more_monitoring_objects",
    )
    def test_get_visualization_of_dummy_indicator_to_test_sites_in_context(
        self, client, users, monitoring_objects, protocols
    ):
        flore_protocol = protocols["mheo_flore_test"]
        with db.session.begin_nested():
            indicator = Indicator(
                name="dummy indicator testing sites in the context",
                id_protocol=flore_protocol.id_module,
                source_code="moy_superficies = gn_mean(sites.superficie_mètres_carrés)",
            )
            db.session.add(indicator)

            scalar_block = VizBlockConfig(
                indicator=indicator,
                title="Moyenne superficies",
                type=VizBlockType.scalar,
                params={
                    "variable": "moy_superficies",
                },
            )
            db.session.add(scalar_block)

        set_logged_user(client, users["admin"])
        sites_group = self._get_sites_group(monitoring_objects)
        response = client.post(
            url_for(
                "calculatrice.get_indicator_visualization", indicator_id=indicator.id_indicator
            ),
            data={
                "sites_group_id": sites_group.id_sites_group,
                "campaigns": [{"start_date": "2023-01-01", "end_date": "2023-12-31"}],
                "viz_type": "campaign",
            },
        )
        assert response.status_code == 200
        viz_blocks = response.json["vizBlocks"]
        assert len(viz_blocks) == 1
        scalar_viz_block = viz_blocks[0]
        assert scalar_viz_block["data"]["figure"] == "2.00"

    @pytest.mark.usefixtures(
        "calculatrice_permissions",
        "more_monitoring_objects",
    )
    def test_get_visualization_of_indicator_check_error(
        self, client, users, monitoring_objects, protocols
    ):
        flore_protocol = protocols["mheo_flore_test"]
        with db.session.begin_nested():
            indicator = Indicator(
                name="dummy indicator testing custom indicator error",
                id_protocol=flore_protocol.id_module,
                source_code="""
nb_sites=len(sites)
if nb_sites < 20:
    raise IndicatorError(
        f"Cet indicateur nécessite au moins 20 sites. La sélection inclut {nb_sites} sites."
    )
""",
            )
            db.session.add(indicator)

        set_logged_user(client, users["admin"])
        sites_group = self._get_sites_group(monitoring_objects)
        response = client.post(
            url_for(
                "calculatrice.get_indicator_visualization", indicator_id=indicator.id_indicator
            ),
            data={
                "sites_group_id": sites_group.id_sites_group,
                "campaigns": [{"start_date": "2023-01-01", "end_date": "2023-12-31"}],
                "viz_type": "campaign",
            },
        )
        assert response.status_code == 200
        error = response.json["error"]
        assert error["type"] == VisualizationErrorType.public.value
        assert (
            error["message"]
            == "Cet indicateur nécessite au moins 20 sites. La sélection inclut 5 sites."
        )
        viz_blocks = response.json["vizBlocks"]
        assert len(viz_blocks) == 0

    @pytest.mark.usefixtures(
        "calculatrice_permissions",
        "more_monitoring_objects",
    )
    def test_get_visualization_of_indicator_internal_error(
        self, client, users, monitoring_objects, protocols
    ):
        flore_protocol = protocols["mheo_flore_test"]
        with db.session.begin_nested():
            indicator = Indicator(
                name="dummy indicator testing custom indicator error",
                id_protocol=flore_protocol.id_module,
                source_code="""
# This comment adds a line to check proper detection of traceback line numbers
result = 1 / 0
""",
            )
            db.session.add(indicator)

        set_logged_user(client, users["admin"])
        sites_group = self._get_sites_group(monitoring_objects)
        response = client.post(
            url_for(
                "calculatrice.get_indicator_visualization", indicator_id=indicator.id_indicator
            ),
            data={
                "sites_group_id": sites_group.id_sites_group,
                "campaigns": [{"start_date": "2023-01-01", "end_date": "2023-12-31"}],
                "viz_type": "campaign",
            },
        )
        assert response.status_code == 200
        error = response.json["error"]
        assert error["type"] == VisualizationErrorType.internal.value
        assert error["message"] == "ZeroDivisionError: division by zero at line 3 of campaign"
        viz_blocks = response.json["vizBlocks"]
        assert len(viz_blocks) == 0

    @pytest.mark.usefixtures(
        "calculatrice_permissions",
        "more_monitoring_objects",
    )
    def test_get_visualization_of_indicator_deep_internal_error(
        self, client, users, monitoring_objects, protocols
    ):
        flore_protocol = protocols["mheo_flore_test"]
        with db.session.begin_nested():
            indicator = Indicator(
                name="dummy indicator testing custom indicator error",
                id_protocol=flore_protocol.id_module,
                source_code="""
# This comment adds a line to check proper detection of traceback line numbers
def foo():
  return 1 / 0
result = foo()
""",
            )
            db.session.add(indicator)

        set_logged_user(client, users["admin"])
        sites_group = self._get_sites_group(monitoring_objects)
        response = client.post(
            url_for(
                "calculatrice.get_indicator_visualization", indicator_id=indicator.id_indicator
            ),
            data={
                "sites_group_id": sites_group.id_sites_group,
                "campaigns": [{"start_date": "2023-01-01", "end_date": "2023-12-31"}],
                "viz_type": "campaign",
            },
        )
        assert response.status_code == 200
        error = response.json["error"]
        assert error["type"] == VisualizationErrorType.internal.value
        assert error["message"] == "ZeroDivisionError: division by zero at line 4 of campaign"
        viz_blocks = response.json["vizBlocks"]
        assert len(viz_blocks) == 0

    @pytest.mark.usefixtures(
        "calculatrice_permissions",
        "more_monitoring_objects",
    )
    def test_get_visualization_of_indicator_deep_external_error(
        self, client, users, monitoring_objects, protocols
    ):
        flore_protocol = protocols["mheo_flore_test"]
        with db.session.begin_nested():
            indicator = Indicator(
                name="dummy indicator testing custom indicator error",
                id_protocol=flore_protocol.id_module,
                source_code="""# This comment adds a line to check proper
# detection of traceback line numbers
def foo():
    return gn_median([])
result = foo()
""",
            )
            db.session.add(indicator)

        set_logged_user(client, users["admin"])
        sites_group = self._get_sites_group(monitoring_objects)
        response = client.post(
            url_for(
                "calculatrice.get_indicator_visualization", indicator_id=indicator.id_indicator
            ),
            data={
                "sites_group_id": sites_group.id_sites_group,
                "campaigns": [{"start_date": "2098-01-01", "end_date": "2099-12-31"}],
                "viz_type": "campaign",
            },
        )
        assert response.status_code == 200
        error = response.json["error"]
        assert error["type"] == VisualizationErrorType.internal.value
        assert "IndicatorFrameworkError" in error["message"]
        assert "gn_median" in error["message"]
        assert (
            "'prop_collection' argument must be a PropertyCollection at line 4 of campaign"
            in error["message"]
        )
        viz_blocks = response.json["vizBlocks"]
        assert len(viz_blocks) == 0

    @pytest.mark.usefixtures(
        "calculatrice_permissions",
        "more_monitoring_objects",
    )
    def test_get_visualization_of_indicator_as_gestionnaire_no_data_error(
        self, client, users, monitoring_objects, protocols
    ):
        flore_protocol = protocols["mheo_flore_test"]
        with db.session.begin_nested():
            indicator = Indicator(
                name="dummy indicator testing no data error",
                id_protocol=flore_protocol.id_module,
                source_code="""# There are sites
site_prop = sites.superficie_mètres_carrés
# But no visits for those dates -> should fail
visit_prop = visites.durée_secondes
    """,
            )
            db.session.add(indicator)

        set_logged_user(client, users["gestionnaire"])
        sites_group = self._get_sites_group(monitoring_objects)
        response = client.post(
            url_for(
                "calculatrice.get_indicator_visualization", indicator_id=indicator.id_indicator
            ),
            data={
                "sites_group_id": sites_group.id_sites_group,
                "campaigns": [{"start_date": "2098-01-01", "end_date": "2099-12-31"}],
                "viz_type": "campaign",
            },
        )
        assert response.status_code == 200
        error = response.json["error"]
        assert error["type"] == VisualizationErrorType.public.value
        assert (
            error["message"]
            == "Cannot compute the indicator because there are no visits for the given parameters"
        )
        viz_blocks = response.json["vizBlocks"]
        assert len(viz_blocks) == 0

    @pytest.mark.usefixtures(
        "calculatrice_permissions",
        "more_monitoring_objects",
    )
    def test_get_visualization_of_indicator_no_property_error(
        self, client, users, monitoring_objects, protocols
    ):
        flore_protocol = protocols["mheo_flore_test"]
        with db.session.begin_nested():
            indicator = Indicator(
                name="dummy indicator testing no property error",
                id_protocol=flore_protocol.id_module,
                source_code="""# The foo property does not exist
prop = sites.foo
    """,
            )
            db.session.add(indicator)

        set_logged_user(client, users["admin"])
        sites_group = self._get_sites_group(monitoring_objects)
        response = client.post(
            url_for(
                "calculatrice.get_indicator_visualization", indicator_id=indicator.id_indicator
            ),
            data={
                "sites_group_id": sites_group.id_sites_group,
                "campaigns": [{"start_date": "2023-01-01", "end_date": "2023-12-31"}],
                "viz_type": "campaign",
            },
        )
        assert response.status_code == 200
        error = response.json["error"]
        assert error["type"] == VisualizationErrorType.internal.value
        assert error["message"] == (
            "AttributeError: 'MonitoringCollection' object 'sites' has no property 'foo' "
            "at line 2 of campaign"
        )
        viz_blocks = response.json["vizBlocks"]
        assert len(viz_blocks) == 0

    @pytest.mark.usefixtures(
        "calculatrice_permissions",
        "more_monitoring_objects",
    )
    def test_get_visualization_of_indicator_overview_internal_error(
        self, client, users, monitoring_objects, protocols
    ):
        flore_protocol = protocols["mheo_flore_test"]
        with db.session.begin_nested():
            indicator = Indicator(
                name="dummy indicator testing custom indicator error",
                id_protocol=flore_protocol.id_module,
                source_code="foo=42",
                overview_source_code="bar = 1 / 0",
            )
            db.session.add(indicator)

        set_logged_user(client, users["admin"])
        sites_group = self._get_sites_group(monitoring_objects)
        response = client.post(
            url_for(
                "calculatrice.get_indicator_visualization", indicator_id=indicator.id_indicator
            ),
            data={
                "sites_group_id": sites_group.id_sites_group,
                "campaigns": [{"start_date": "2023-01-01", "end_date": "2023-12-31"}],
                "viz_type": "overview",
            },
        )
        assert response.status_code == 200
        error = response.json["error"]
        assert error["type"] == VisualizationErrorType.internal.value
        assert error["message"] == "ZeroDivisionError: division by zero at line 1 of overview"
        viz_blocks = response.json["vizBlocks"]
        assert len(viz_blocks) == 0

    @pytest.mark.usefixtures(
        "calculatrice_permissions",
        "more_monitoring_objects",
    )
    def test_vizblock_variable_does_not_exist_error(
        self, client, users, monitoring_objects, protocols
    ):
        flore_protocol = protocols["mheo_flore_test"]
        with db.session.begin_nested():
            indicator = Indicator(
                name="dummy indicator testing barChart misconfiguration",
                id_protocol=flore_protocol.id_module,
                source_code="foo=42",
            )
            db.session.add(indicator)

            barchart_block = VizBlockConfig(
                indicator=indicator,
                title="Mon histogramme",
                type=VizBlockType.bar_chart,
                params={"variable": "unknown_variable"},
            )
            db.session.add(barchart_block)

        set_logged_user(client, users["admin"])
        sites_group = self._get_sites_group(monitoring_objects)
        response = client.post(
            url_for(
                "calculatrice.get_indicator_visualization", indicator_id=indicator.id_indicator
            ),
            data={
                "sites_group_id": sites_group.id_sites_group,
                "campaigns": [{"start_date": "2023-01-01", "end_date": "2023-12-31"}],
                "viz_type": "campaign",
            },
        )
        assert response.status_code == 200
        error = response.json["error"]
        assert error["type"] == VisualizationErrorType.internal.value
        assert "unknown_variable" in error["message"]
        assert "does not exist" in error["message"]
        assert response.json["vizBlocks"] == []

    @pytest.mark.usefixtures(
        "calculatrice_permissions",
        "more_monitoring_objects",
    )
    def test_get_visualization_of_indicator_internal_framework_error(
        self, client, users, monitoring_objects, protocols
    ):
        flore_protocol = protocols["mheo_flore_test"]
        with db.session.begin_nested():
            indicator = Indicator(
                name="dummy indicator raising a framework error",
                id_protocol=flore_protocol.id_module,
                source_code="""site_prop = sites.superficie_mètres_carrés
visit_prop = visites.durée_secondes
gn_add(site_prop, visit_prop)
                """,
            )
            db.session.add(indicator)

        set_logged_user(client, users["admin"])
        sites_group = self._get_sites_group(monitoring_objects)
        response = client.post(
            url_for(
                "calculatrice.get_indicator_visualization", indicator_id=indicator.id_indicator
            ),
            data={
                "sites_group_id": sites_group.id_sites_group,
                "campaigns": [{"start_date": "2023-01-01", "end_date": "2023-12-31"}],
                "viz_type": "campaign",
            },
        )

        assert response.status_code == 200
        error = response.json["error"]
        assert error["type"] == VisualizationErrorType.internal.value
        assert "IndicatorFrameworkError" in error["message"]
        assert "gn_add: both property collections should have the same scope" in error["message"]
        viz_blocks = response.json["vizBlocks"]
        assert len(viz_blocks) == 0

    @pytest.mark.usefixtures(
        "calculatrice_permissions",
        "more_monitoring_objects",
    )
    @pytest.mark.parametrize(
        "code, expected_fragment",
        [
            pytest.param(
                'chart = {"labels": ["a", "b", "c"], "datasets": [{"label": "x", "data": [1, 2]}]}',
                "La liste 'data' de 'datasets' doit avoir la même taille que 'labels'.",
                id="datasets_length_mismatch",
            ),
            pytest.param(
                'chart = {"datasets": [{"label": "x", "data": [1]}]}',
                "'labels': ['Missing data for required field.']",
                id="missing_labels",
            ),
            pytest.param(
                'chart = {"labels": ["a"]}',
                "'datasets': ['Missing data for required field.']",
                id="missing_datasets",
            ),
            pytest.param(
                'chart = {"labels": ["a", "b"], "datasets": [{"label": "x", "data": [1, "oops"]}]}',
                "'data': {1: ['Not a valid number.']}",
                id="non_numeric_data",
            ),
            pytest.param(
                'chart = {"labels": ["a"], "datasets": [{"label": "x"}]}',
                "'data': ['Missing data for required field.']",
                id="missing_dataset_data",
            ),
        ],
    )
    def test_get_visualization_of_barchart_misconfiguration(
        self, client, users, monitoring_objects, protocols, code, expected_fragment
    ):
        flore_protocol = protocols["mheo_flore_test"]
        with db.session.begin_nested():
            indicator = Indicator(
                name="dummy indicator testing barChart misconfiguration",
                id_protocol=flore_protocol.id_module,
                source_code=code,
            )
            db.session.add(indicator)

            barchart_block = VizBlockConfig(
                indicator=indicator,
                title="Mon histogramme",
                type=VizBlockType.bar_chart,
                params={"variable": "chart"},
            )
            db.session.add(barchart_block)

        set_logged_user(client, users["admin"])
        sites_group = self._get_sites_group(monitoring_objects)
        response = client.post(
            url_for(
                "calculatrice.get_indicator_visualization", indicator_id=indicator.id_indicator
            ),
            data={
                "sites_group_id": sites_group.id_sites_group,
                "campaigns": [{"start_date": "2023-01-01", "end_date": "2023-12-31"}],
                "viz_type": "campaign",
            },
        )
        assert response.status_code == 200
        error = response.json["error"]
        assert error["type"] == VisualizationErrorType.internal.value
        assert "Mon histogramme" in error["message"]
        assert "bar_chart" in error["message"]
        assert expected_fragment in error["message"]
        assert response.json["vizBlocks"] == []

    def test_error_login_required(self, client, monitoring_objects, indicators):
        logout_user()
        i02_abondance = indicators["i02_abondance"]
        sites_group = self._get_sites_group(monitoring_objects)
        response = client.post(
            url_for(
                "calculatrice.get_indicator_visualization", indicator_id=i02_abondance.id_indicator
            ),
            data={
                "sites_group_id": sites_group.id_sites_group,
                "campaigns": [{"start_date": "2023-01-01", "end_date": "2023-12-31"}],
                "viz_type": "campaign",
            },
        )
        assert response.status_code == 401

    def test_error_read_permission_needed(self, client, users, monitoring_objects, indicators):
        i02_abondance = indicators["i02_abondance"]
        set_logged_user(client, users["public"])
        sites_group = self._get_sites_group(monitoring_objects)
        response = client.post(
            url_for(
                "calculatrice.get_indicator_visualization", indicator_id=i02_abondance.id_indicator
            ),
            data={
                "sites_group_id": sites_group.id_sites_group,
                "campaigns": [{"start_date": "2023-01-01", "end_date": "2023-12-31"}],
                "viz_type": "campaign",
            },
        )
        assert response.status_code == 403


class TestEditIndicatorCode:
    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_indicator_code(self, client, users, protocol_with_indicators):
        set_logged_user(client, users["admin"])
        indicator = protocol_with_indicators["indicators"][0]
        new_code = "moyenne = gn_mean(visites.duree_secondes)"
        response = client.put(
            url_for("calculatrice.edit_indicator_code", indicator_id=indicator.id_indicator),
            json={"sourceCode": new_code},
        )
        assert response.status_code == 204

        db.session.refresh(indicator)
        assert indicator.source_code == new_code

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_indicator_code_handles_accented_characters(
        self, client, users, protocol_with_indicators
    ):
        set_logged_user(client, users["admin"])
        indicator = protocol_with_indicators["indicators"][0]
        new_code = "température_fraîche = True"
        response = client.put(
            url_for("calculatrice.edit_indicator_code", indicator_id=indicator.id_indicator),
            json={"sourceCode": new_code},
        )
        assert response.status_code == 204

        db.session.refresh(indicator)
        assert indicator.source_code == new_code

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_indicator_code_handles_single_quotes(
        self, client, users, protocol_with_indicators
    ):
        set_logged_user(client, users["admin"])
        indicator = protocol_with_indicators["indicators"][0]
        new_code = "var = 'foo'"
        response = client.put(
            url_for("calculatrice.edit_indicator_code", indicator_id=indicator.id_indicator),
            json={"sourceCode": new_code},
        )
        assert response.status_code == 204

        db.session.refresh(indicator)
        assert indicator.source_code == new_code

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_indicator_code_handles_double_quotes(
        self, client, users, protocol_with_indicators
    ):
        set_logged_user(client, users["admin"])
        indicator = protocol_with_indicators["indicators"][0]
        new_code = 'var = "bar"'
        response = client.put(
            url_for("calculatrice.edit_indicator_code", indicator_id=indicator.id_indicator),
            json={"sourceCode": new_code},
        )
        assert response.status_code == 204

        db.session.refresh(indicator)
        assert indicator.source_code == new_code

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_indicator_code_overwrites_existing_code(
        self, client, users, protocol_with_indicators
    ):
        indicator = protocol_with_indicators["indicators"][0]
        with db.session.begin_nested():
            indicator.source_code = "old = 1"
        set_logged_user(client, users["admin"])
        response = client.put(
            url_for("calculatrice.edit_indicator_code", indicator_id=indicator.id_indicator),
            json={"sourceCode": "new = 2"},
        )
        assert response.status_code == 204

        db.session.refresh(indicator)
        assert indicator.source_code == "new = 2"

    @pytest.mark.usefixtures("calculatrice_permissions", "users")
    def test_edit_indicator_code_login_required_error(self, client, protocol_with_indicators):
        logout_user()
        indicator = protocol_with_indicators["indicators"][0]
        response = client.put(
            url_for("calculatrice.edit_indicator_code", indicator_id=indicator.id_indicator),
            data="moyenne = 1",
        )
        assert response.status_code == 401

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_indicator_code_needs_update_permission_error(
        self, client, users, protocol_with_indicators
    ):
        set_logged_user(client, users["gestionnaire"])
        indicator = protocol_with_indicators["indicators"][0]
        response = client.put(
            url_for("calculatrice.edit_indicator_code", indicator_id=indicator.id_indicator),
            data="moyenne = 1",
        )
        assert response.status_code == 403

    @pytest.mark.usefixtures("calculatrice_permissions", "protocol_with_indicators")
    def test_edit_indicator_code_not_found_error(self, client, users):
        set_logged_user(client, users["admin"])
        response = client.put(
            url_for("calculatrice.edit_indicator_code", indicator_id=12345),
            data="moyenne = 1",
        )
        assert response.status_code == 404


class TestGetIndicatorDetails:
    @pytest.mark.usefixtures("calculatrice_permissions")
    @pytest.mark.usefixtures(
        "calculatrice_permissions",
        "i02_abondance_viz_blocks",
    )
    def test_get_indicator_details(self, client, users, indicators):
        i02_abondance = indicators["i02_abondance"]
        set_logged_user(client, users["admin"])
        response = client.get(
            url_for("calculatrice.get_indicator_details", indicator_id=i02_abondance.id_indicator)
        )
        assert response.status_code == 200
        data = response.json
        assert "visualizationBlockConfigs" in data
        assert len(data["visualizationBlockConfigs"]) == 4
        assert "referenceTables" in data
        assert len(data["referenceTables"]) == 2

    @pytest.mark.usefixtures(
        "calculatrice_permissions",
        "i02_abondance_viz_blocks",
        "i02_abondance_overview_viz_blocks",
    )
    def test_get_indicator_details_separates_campaign_and_overview(self, client, users, indicators):
        i02_abondance = indicators["i02_abondance"]
        set_logged_user(client, users["admin"])
        response = client.get(
            url_for("calculatrice.get_indicator_details", indicator_id=i02_abondance.id_indicator)
        )
        assert response.status_code == 200
        data = response.json
        assert data["overviewSourceCode"] == i02_abondance.overview_source_code
        assert len(data["visualizationBlockConfigs"]) == 4
        assert len(data["overviewVisualizationBlockConfigs"]) == 2
        campaign_ids = {vb["id"] for vb in data["visualizationBlockConfigs"]}
        overview_ids = {vb["id"] for vb in data["overviewVisualizationBlockConfigs"]}
        assert campaign_ids.isdisjoint(overview_ids)

    @pytest.mark.usefixtures(
        "calculatrice_permissions",
        "i02_abondance_viz_blocks",
        "i02_abondance_overview_viz_blocks",
        "i02_abondance_statistical_tests_viz_blocks",
    )
    def test_get_indicator_details_includes_statistical_tests(self, client, users, indicators):
        i02_abondance = indicators["i02_abondance"]
        set_logged_user(client, users["admin"])
        response = client.get(
            url_for("calculatrice.get_indicator_details", indicator_id=i02_abondance.id_indicator)
        )
        assert response.status_code == 200
        data = response.json
        assert data["statisticalTestsSourceCode"] == i02_abondance.statistical_tests_source_code
        assert len(data["statisticalTestsVisualizationBlockConfigs"]) == 3

    @pytest.mark.usefixtures("calculatrice_permissions", "users")
    def test_get_indicator_details_login_required_error(self, client, indicators):
        logout_user()
        i02_abondance = indicators["i02_abondance"]
        response = client.get(
            url_for("calculatrice.get_indicator_details", indicator_id=i02_abondance.id_indicator)
        )
        assert response.status_code == 401

    @pytest.mark.usefixtures(
        "calculatrice_permissions",
        "i02_abondance_viz_blocks",
    )
    def test_get_indicator_details_needs_permission_error(self, client, users, indicators):
        i02_abondance = indicators["i02_abondance"]
        set_logged_user(client, users["gestionnaire"])
        response = client.get(
            url_for("calculatrice.get_indicator_details", indicator_id=i02_abondance.id_indicator)
        )
        assert response.status_code == 403

    @pytest.mark.usefixtures("calculatrice_permissions", "indicators")
    def test_get_indicator_details_not_found_error(self, client, users):
        set_logged_user(client, users["admin"])
        response = client.get(url_for("calculatrice.get_indicator_details", indicator_id=12345))
        assert response.status_code == 404


class TestEditIndicatorVizBlocks:
    @staticmethod
    def _create_indicator(protocol, code=""):
        with db.session.begin_nested():
            indicator = Indicator(
                name="TestIndicator",
                id_protocol=protocol.id_module,
                description="This is the test indicator description.",
                source_code=code,
            )
            db.session.add(indicator)
        return indicator

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_vizblocks(self, client, users, protocol):
        set_logged_user(client, users["admin"])
        code = "moyenne = gn_mean(visites.duree_secondes)"
        indicator = self._create_indicator(protocol, code)

        response = client.put(
            url_for(
                "calculatrice.update_indicator_viz_blocks", indicator_id=indicator.id_indicator
            ),
            json=[{"title": "foobar", "type": "bar_chart"}],
        )

        assert response.status_code == 204

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_vizblocks_with_overwriting(self, client, users, protocol):
        set_logged_user(client, users["admin"])
        indicator = self._create_indicator(protocol, code="foo=42")
        with db.session.begin_nested():
            vizblock1 = VizBlockConfig(title="Test old vizblock 1", type=VizBlockType.scalar)
            indicator.viz_block_configs.append(vizblock1)
            vizblock2 = VizBlockConfig(title="Test old vizblock 2", type=VizBlockType.bar_chart)
            indicator.viz_block_configs.append(vizblock2)

        response = client.put(
            url_for(
                "calculatrice.update_indicator_viz_blocks", indicator_id=indicator.id_indicator
            ),
            json=[{"title": "New vizblock", "type": "scalar", "params": {"variable": "bar"}}],
        )

        assert response.status_code == 204
        assert len(indicator.viz_block_configs) == 1
        vizblock = indicator.viz_block_configs[0]
        assert vizblock.title == "New vizblock"
        assert vizblock.type == VizBlockType.scalar
        assert vizblock.params == {"variable": "bar"}

    @pytest.mark.usefixtures("calculatrice_permissions", "users")
    def test_edit_vizblocks_login_required_error(self, client):
        logout_user()
        does_not_matter = 12345

        response = client.put(
            url_for("calculatrice.update_indicator_viz_blocks", indicator_id=does_not_matter),
            json=[],
        )

        assert response.status_code == 401

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_vizblocks_needs_create_permission_error(self, client, users):
        set_logged_user(client, users["gestionnaire"])
        does_not_matter = 12345

        response = client.put(
            url_for("calculatrice.update_indicator_viz_blocks", indicator_id=does_not_matter),
            json=[],
        )

        assert response.status_code == 403

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_vizblocks_indicator_not_found_error(self, client, users):
        set_logged_user(client, users["admin"])
        does_not_exist = 12345

        response = client.put(
            url_for("calculatrice.update_indicator_viz_blocks", indicator_id=does_not_exist),
            json=[],
        )
        assert response.status_code == 404

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_vizblocks_list_expected_error(self, client, users, protocol):
        set_logged_user(client, users["admin"])
        indicator = self._create_indicator(protocol)

        response = client.put(
            url_for(
                "calculatrice.update_indicator_viz_blocks", indicator_id=indicator.id_indicator
            ),
            json={"title": "foobar", "type": "bar_chart"},
        )

        assert response.status_code == 400

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_vizblocks_unknown_type_error(self, client, users, protocol):
        set_logged_user(client, users["admin"])
        indicator = self._create_indicator(protocol)
        unknown_type = "unknown_enum_value"

        response = client.put(
            url_for(
                "calculatrice.update_indicator_viz_blocks", indicator_id=indicator.id_indicator
            ),
            json=[{"title": "foobar", "type": unknown_type}],
        )

        assert response.status_code == 400
        assert "type" in response.json["0"]


class TestEditIndicatorOverviewCode:
    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_indicator_overview_code(self, client, users, protocol_with_indicators):
        set_logged_user(client, users["admin"])
        indicator = protocol_with_indicators["indicators"][0]
        original_code = indicator.source_code
        new_code = "température_fraîche = True"
        response = client.put(
            url_for(
                "calculatrice.edit_indicator_overview_code", indicator_id=indicator.id_indicator
            ),
            json={"code": new_code},
        )
        assert response.status_code == 204

        db.session.refresh(indicator)
        assert indicator.overview_source_code == new_code
        assert indicator.source_code == original_code

    @pytest.mark.usefixtures("calculatrice_permissions", "users")
    def test_edit_indicator_overview_code_login_required_error(self, client):
        logout_user()
        response = client.put(
            url_for("calculatrice.edit_indicator_overview_code", indicator_id=12345),
            json={"code": "moyenne = 1"},
        )
        assert response.status_code == 401

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_indicator_overview_code_needs_permission_error(
        self, client, users, protocol_with_indicators
    ):
        set_logged_user(client, users["gestionnaire"])
        indicator = protocol_with_indicators["indicators"][0]
        response = client.put(
            url_for(
                "calculatrice.edit_indicator_overview_code", indicator_id=indicator.id_indicator
            ),
            json={"code": "moyenne = 1"},
        )
        assert response.status_code == 403

    @pytest.mark.usefixtures("calculatrice_permissions", "protocol_with_indicators")
    def test_edit_indicator_overview_code_not_found_error(self, client, users):
        set_logged_user(client, users["admin"])
        response = client.put(
            url_for("calculatrice.edit_indicator_overview_code", indicator_id=12345),
            json={"code": "moyenne = 1"},
        )
        assert response.status_code == 404


class TestGetIndicatorOverviewCodeVariables:
    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_get_indicator_overview_code_variables(self, client, users, indicators):
        set_logged_user(client, users["admin"])
        i02_abondance = indicators["i02_abondance"]
        response = client.get(
            url_for(
                "calculatrice.get_indicator_overview_code_variables",
                indicator_id=i02_abondance.id_indicator,
            )
        )
        assert response.status_code == 200
        assert response.json == [
            "data",
            "datasets",
            "labels",
            "tableau_médianes",
            "évolution",
        ]

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_get_indicator_overview_code_variables_ignores_campaign_code(
        self, client, users, protocol_with_indicators
    ):
        set_logged_user(client, users["admin"])
        indicator = protocol_with_indicators["indicators"][0]
        with db.session.begin_nested():
            indicator.source_code = "campaign_var = 1"
            indicator.overview_source_code = "overview_var = 2"
        response = client.get(
            url_for(
                "calculatrice.get_indicator_overview_code_variables",
                indicator_id=indicator.id_indicator,
            )
        )
        assert response.status_code == 200
        assert response.json == ["overview_var"]

    @pytest.mark.usefixtures("calculatrice_permissions", "users")
    def test_get_indicator_overview_code_variables_login_required_error(self, client):
        logout_user()
        response = client.get(
            url_for("calculatrice.get_indicator_overview_code_variables", indicator_id=12345)
        )
        assert response.status_code == 401

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_get_indicator_overview_code_variables_needs_permission_error(
        self, client, users, indicators
    ):
        set_logged_user(client, users["gestionnaire"])
        i02_abondance = indicators["i02_abondance"]
        response = client.get(
            url_for(
                "calculatrice.get_indicator_overview_code_variables",
                indicator_id=i02_abondance.id_indicator,
            )
        )
        assert response.status_code == 403

    @pytest.mark.usefixtures("calculatrice_permissions", "indicators")
    def test_get_indicator_overview_code_variables_not_found_error(self, client, users):
        set_logged_user(client, users["admin"])
        response = client.get(
            url_for("calculatrice.get_indicator_overview_code_variables", indicator_id=12345)
        )
        assert response.status_code == 404


class TestEditIndicatorOverviewVizBlocks:
    @staticmethod
    def _create_indicator(protocol, code=""):
        with db.session.begin_nested():
            indicator = Indicator(
                name="TestIndicator",
                id_protocol=protocol.id_module,
                description="This is the test indicator description.",
                source_code=code,
            )
            db.session.add(indicator)
        return indicator

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_overview_vizblocks(self, client, users, protocol):
        set_logged_user(client, users["admin"])
        indicator = self._create_indicator(protocol)

        response = client.put(
            url_for(
                "calculatrice.update_indicator_overview_viz_blocks",
                indicator_id=indicator.id_indicator,
            ),
            json=[{"title": "foobar", "type": "bar_chart"}],
        )

        assert response.status_code == 204
        assert len(indicator.viz_block_configs) == 1
        assert indicator.viz_block_configs[0].scope == VizBlockScope.overview

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_overview_vizblocks_with_overwriting(self, client, users, protocol):
        set_logged_user(client, users["admin"])
        indicator = self._create_indicator(protocol, code="foo=42")
        with db.session.begin_nested():
            indicator.viz_block_configs.append(
                VizBlockConfig(
                    title="Old overview 1", type=VizBlockType.scalar, scope=VizBlockScope.overview
                )
            )
            indicator.viz_block_configs.append(
                VizBlockConfig(
                    title="Old overview 2",
                    type=VizBlockType.bar_chart,
                    scope=VizBlockScope.overview,
                )
            )

        response = client.put(
            url_for(
                "calculatrice.update_indicator_overview_viz_blocks",
                indicator_id=indicator.id_indicator,
            ),
            json=[{"title": "New vizblock", "type": "scalar", "params": {"variable": "bar"}}],
        )

        assert response.status_code == 204
        assert len(indicator.viz_block_configs) == 1
        vizblock = indicator.viz_block_configs[0]
        assert vizblock.title == "New vizblock"
        assert vizblock.type == VizBlockType.scalar
        assert vizblock.scope == VizBlockScope.overview
        assert vizblock.params == {"variable": "bar"}

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_overview_vizblocks_leaves_campaign_vizblocks_untouched(
        self, client, users, protocol
    ):
        set_logged_user(client, users["admin"])
        indicator = self._create_indicator(protocol)
        with db.session.begin_nested():
            indicator.viz_block_configs.append(
                VizBlockConfig(
                    title="Campaign block", type=VizBlockType.scalar, scope=VizBlockScope.campaign
                )
            )
            indicator.viz_block_configs.append(
                VizBlockConfig(
                    title="Old overview", type=VizBlockType.scalar, scope=VizBlockScope.overview
                )
            )

        response = client.put(
            url_for(
                "calculatrice.update_indicator_overview_viz_blocks",
                indicator_id=indicator.id_indicator,
            ),
            json=[{"title": "New overview", "type": "scalar"}],
        )

        assert response.status_code == 204
        titles_by_scope = {vb.scope: vb.title for vb in indicator.viz_block_configs}
        assert titles_by_scope == {
            VizBlockScope.campaign: "Campaign block",
            VizBlockScope.overview: "New overview",
        }

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_campaign_vizblocks_leaves_overview_vizblocks_untouched(
        self, client, users, protocol
    ):
        set_logged_user(client, users["admin"])
        indicator = self._create_indicator(protocol)
        with db.session.begin_nested():
            indicator.viz_block_configs.append(
                VizBlockConfig(title="Old campaign", type=VizBlockType.scalar)
            )
            indicator.viz_block_configs.append(
                VizBlockConfig(
                    title="Overview block", type=VizBlockType.scalar, scope=VizBlockScope.overview
                )
            )

        response = client.put(
            url_for(
                "calculatrice.update_indicator_viz_blocks", indicator_id=indicator.id_indicator
            ),
            json=[{"title": "New campaign", "type": "scalar"}],
        )

        assert response.status_code == 204
        titles_by_scope = {vb.scope: vb.title for vb in indicator.viz_block_configs}
        assert titles_by_scope == {
            VizBlockScope.campaign: "New campaign",
            VizBlockScope.overview: "Overview block",
        }

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_overview_vizblocks_scope_in_payload_error(self, client, users, protocol):
        set_logged_user(client, users["admin"])
        indicator = self._create_indicator(protocol)

        response = client.put(
            url_for(
                "calculatrice.update_indicator_overview_viz_blocks",
                indicator_id=indicator.id_indicator,
            ),
            json=[{"title": "foobar", "type": "scalar", "scope": "campaign"}],
        )

        assert response.status_code == 400
        assert "scope" in response.json["0"]

    @pytest.mark.usefixtures("calculatrice_permissions", "users")
    def test_edit_overview_vizblocks_login_required_error(self, client):
        logout_user()
        response = client.put(
            url_for("calculatrice.update_indicator_overview_viz_blocks", indicator_id=12345),
            json=[],
        )
        assert response.status_code == 401

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_overview_vizblocks_needs_permission_error(self, client, users):
        set_logged_user(client, users["gestionnaire"])
        response = client.put(
            url_for("calculatrice.update_indicator_overview_viz_blocks", indicator_id=12345),
            json=[],
        )
        assert response.status_code == 403

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_overview_vizblocks_indicator_not_found_error(self, client, users):
        set_logged_user(client, users["admin"])
        response = client.put(
            url_for("calculatrice.update_indicator_overview_viz_blocks", indicator_id=12345),
            json=[],
        )
        assert response.status_code == 404

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_overview_vizblocks_list_expected_error(self, client, users, protocol):
        set_logged_user(client, users["admin"])
        indicator = self._create_indicator(protocol)

        response = client.put(
            url_for(
                "calculatrice.update_indicator_overview_viz_blocks",
                indicator_id=indicator.id_indicator,
            ),
            json={"title": "foobar", "type": "bar_chart"},
        )

        assert response.status_code == 400

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_overview_vizblocks_unknown_type_error(self, client, users, protocol):
        set_logged_user(client, users["admin"])
        indicator = self._create_indicator(protocol)

        response = client.put(
            url_for(
                "calculatrice.update_indicator_overview_viz_blocks",
                indicator_id=indicator.id_indicator,
            ),
            json=[{"title": "foobar", "type": "unknown_enum_value"}],
        )

        assert response.status_code == 400
        assert "type" in response.json["0"]


class TestEditIndicatorStatisticalTestsCode:
    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_indicator_statistical_tests_code(self, client, users, protocol_with_indicators):
        set_logged_user(client, users["admin"])
        indicator = protocol_with_indicators["indicators"][0]
        original_code = indicator.source_code
        new_code = "température_fraîche = True"
        response = client.put(
            url_for(
                "calculatrice.edit_indicator_statistical_tests_code",
                indicator_id=indicator.id_indicator,
            ),
            json={"sourceCode": new_code},
        )
        assert response.status_code == 204

        db.session.refresh(indicator)
        assert indicator.statistical_tests_source_code == new_code
        assert indicator.source_code == original_code

    @pytest.mark.usefixtures("calculatrice_permissions", "users")
    def test_edit_indicator_statistical_tests_code_login_required_error(self, client):
        logout_user()
        response = client.put(
            url_for("calculatrice.edit_indicator_statistical_tests_code", indicator_id=12345),
            json={"sourceCode": "moyenne = 1"},
        )
        assert response.status_code == 401

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_indicator_statistical_tests_code_needs_permission_error(
        self, client, users, protocol_with_indicators
    ):
        set_logged_user(client, users["gestionnaire"])
        indicator = protocol_with_indicators["indicators"][0]
        response = client.put(
            url_for(
                "calculatrice.edit_indicator_statistical_tests_code",
                indicator_id=indicator.id_indicator,
            ),
            json={"sourceCode": "moyenne = 1"},
        )
        assert response.status_code == 403

    @pytest.mark.usefixtures("calculatrice_permissions", "protocol_with_indicators")
    def test_edit_indicator_statistical_tests_code_not_found_error(self, client, users):
        set_logged_user(client, users["admin"])
        response = client.put(
            url_for("calculatrice.edit_indicator_statistical_tests_code", indicator_id=12345),
            json={"sourceCode": "moyenne = 1"},
        )
        assert response.status_code == 404


class TestGetIndicatorStatisticalTestsCodeVariables:
    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_get_indicator_statistical_tests_code_variables(self, client, users, indicators):
        set_logged_user(client, users["admin"])
        i02_abondance = indicators["i02_abondance"]
        response = client.get(
            url_for(
                "calculatrice.get_indicator_statistical_tests_code_variables",
                indicator_id=i02_abondance.id_indicator,
            )
        )
        assert response.status_code == 200
        assert response.json == [
            "cramer_v",
            "cramer_v_variables",
            "he_0",
            "he_1",
            "he_counts_0",
            "he_counts_1",
            "i",
            "is_last",
            "moyenne_he0",
            "moyenne_he1",
            "médiane0",
            "médiane1",
            "nb_classes",
            "next0",
            "next1",
            "prev0",
            "prev1",
            "value0",
            "value1",
            "variables",
            "wilcoxon",
            "écart",
        ]

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_get_indicator_statistical_tests_code_variables_ignores_campaign_code(
        self, client, users, protocol_with_indicators
    ):
        set_logged_user(client, users["admin"])
        indicator = protocol_with_indicators["indicators"][0]
        with db.session.begin_nested():
            indicator.source_code = "campaign_var = 1"
            indicator.statistical_tests_source_code = "statistical_tests_var = 2"
        response = client.get(
            url_for(
                "calculatrice.get_indicator_statistical_tests_code_variables",
                indicator_id=indicator.id_indicator,
            )
        )
        assert response.status_code == 200
        assert response.json == ["statistical_tests_var"]

    @pytest.mark.usefixtures("calculatrice_permissions", "users")
    def test_get_indicator_statistical_tests_code_variables_login_required_error(self, client):
        logout_user()
        response = client.get(
            url_for(
                "calculatrice.get_indicator_statistical_tests_code_variables", indicator_id=12345
            )
        )
        assert response.status_code == 401

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_get_indicator_statistical_tests_code_variables_needs_permission_error(
        self, client, users, indicators
    ):
        set_logged_user(client, users["gestionnaire"])
        i02_abondance = indicators["i02_abondance"]
        response = client.get(
            url_for(
                "calculatrice.get_indicator_statistical_tests_code_variables",
                indicator_id=i02_abondance.id_indicator,
            )
        )
        assert response.status_code == 403

    @pytest.mark.usefixtures("calculatrice_permissions", "indicators")
    def test_get_indicator_statistical_tests_code_variables_not_found_error(self, client, users):
        set_logged_user(client, users["admin"])
        response = client.get(
            url_for(
                "calculatrice.get_indicator_statistical_tests_code_variables", indicator_id=12345
            )
        )
        assert response.status_code == 404


class TestEditIndicatorStatisticalTestsVizBlocks:
    @staticmethod
    def _create_indicator(protocol, code=""):
        with db.session.begin_nested():
            indicator = Indicator(
                name="TestIndicator",
                id_protocol=protocol.id_module,
                description="This is the test indicator description.",
                source_code=code,
            )
            db.session.add(indicator)
        return indicator

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_statistical_tests_vizblocks(self, client, users, protocol):
        set_logged_user(client, users["admin"])
        indicator = self._create_indicator(protocol)

        response = client.put(
            url_for(
                "calculatrice.update_indicator_statistical_tests_viz_blocks",
                indicator_id=indicator.id_indicator,
            ),
            json=[{"title": "foobar", "type": "bar_chart"}],
        )

        assert response.status_code == 204
        assert len(indicator.viz_block_configs) == 1
        assert indicator.viz_block_configs[0].scope == VizBlockScope.statistical_tests

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_statistical_tests_vizblocks_with_overwriting(self, client, users, protocol):
        set_logged_user(client, users["admin"])
        indicator = self._create_indicator(protocol, code="foo=42")
        with db.session.begin_nested():
            indicator.viz_block_configs.append(
                VizBlockConfig(
                    title="Old statistical_tests 1",
                    type=VizBlockType.scalar,
                    scope=VizBlockScope.statistical_tests,
                )
            )
            indicator.viz_block_configs.append(
                VizBlockConfig(
                    title="Old statistical_tests 2",
                    type=VizBlockType.bar_chart,
                    scope=VizBlockScope.statistical_tests,
                )
            )

        response = client.put(
            url_for(
                "calculatrice.update_indicator_statistical_tests_viz_blocks",
                indicator_id=indicator.id_indicator,
            ),
            json=[{"title": "New vizblock", "type": "scalar", "params": {"variable": "bar"}}],
        )

        assert response.status_code == 204
        assert len(indicator.viz_block_configs) == 1
        vizblock = indicator.viz_block_configs[0]
        assert vizblock.title == "New vizblock"
        assert vizblock.type == VizBlockType.scalar
        assert vizblock.scope == VizBlockScope.statistical_tests
        assert vizblock.params == {"variable": "bar"}

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_statistical_tests_vizblocks_leaves_campaign_vizblocks_untouched(
        self, client, users, protocol
    ):
        set_logged_user(client, users["admin"])
        indicator = self._create_indicator(protocol)
        with db.session.begin_nested():
            indicator.viz_block_configs.append(
                VizBlockConfig(
                    title="Campaign block", type=VizBlockType.scalar, scope=VizBlockScope.campaign
                )
            )
            indicator.viz_block_configs.append(
                VizBlockConfig(
                    title="Old statistical_tests",
                    type=VizBlockType.scalar,
                    scope=VizBlockScope.statistical_tests,
                )
            )

        response = client.put(
            url_for(
                "calculatrice.update_indicator_statistical_tests_viz_blocks",
                indicator_id=indicator.id_indicator,
            ),
            json=[{"title": "New statistical_tests", "type": "scalar"}],
        )

        assert response.status_code == 204
        titles_by_scope = {vb.scope: vb.title for vb in indicator.viz_block_configs}
        assert titles_by_scope == {
            VizBlockScope.campaign: "Campaign block",
            VizBlockScope.statistical_tests: "New statistical_tests",
        }

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_campaign_vizblocks_leaves_statistical_tests_vizblocks_untouched(
        self, client, users, protocol
    ):
        set_logged_user(client, users["admin"])
        indicator = self._create_indicator(protocol)
        with db.session.begin_nested():
            indicator.viz_block_configs.append(
                VizBlockConfig(title="Old campaign", type=VizBlockType.scalar)
            )
            indicator.viz_block_configs.append(
                VizBlockConfig(
                    title="StatisticalTests block",
                    type=VizBlockType.scalar,
                    scope=VizBlockScope.statistical_tests,
                )
            )

        response = client.put(
            url_for(
                "calculatrice.update_indicator_viz_blocks", indicator_id=indicator.id_indicator
            ),
            json=[{"title": "New campaign", "type": "scalar"}],
        )

        assert response.status_code == 204
        titles_by_scope = {vb.scope: vb.title for vb in indicator.viz_block_configs}
        assert titles_by_scope == {
            VizBlockScope.campaign: "New campaign",
            VizBlockScope.statistical_tests: "StatisticalTests block",
        }

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_statistical_tests_vizblocks_scope_in_payload_error(self, client, users, protocol):
        set_logged_user(client, users["admin"])
        indicator = self._create_indicator(protocol)

        response = client.put(
            url_for(
                "calculatrice.update_indicator_statistical_tests_viz_blocks",
                indicator_id=indicator.id_indicator,
            ),
            json=[{"title": "foobar", "type": "scalar", "scope": "campaign"}],
        )

        assert response.status_code == 400
        assert "scope" in response.json["0"]

    @pytest.mark.usefixtures("calculatrice_permissions", "users")
    def test_edit_statistical_tests_vizblocks_login_required_error(self, client):
        logout_user()
        response = client.put(
            url_for(
                "calculatrice.update_indicator_statistical_tests_viz_blocks", indicator_id=12345
            ),
            json=[],
        )
        assert response.status_code == 401

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_statistical_tests_vizblocks_needs_permission_error(self, client, users):
        set_logged_user(client, users["gestionnaire"])
        response = client.put(
            url_for(
                "calculatrice.update_indicator_statistical_tests_viz_blocks", indicator_id=12345
            ),
            json=[],
        )
        assert response.status_code == 403

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_statistical_tests_vizblocks_indicator_not_found_error(self, client, users):
        set_logged_user(client, users["admin"])
        response = client.put(
            url_for(
                "calculatrice.update_indicator_statistical_tests_viz_blocks", indicator_id=12345
            ),
            json=[],
        )
        assert response.status_code == 404

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_statistical_tests_vizblocks_list_expected_error(self, client, users, protocol):
        set_logged_user(client, users["admin"])
        indicator = self._create_indicator(protocol)

        response = client.put(
            url_for(
                "calculatrice.update_indicator_statistical_tests_viz_blocks",
                indicator_id=indicator.id_indicator,
            ),
            json={"title": "foobar", "type": "bar_chart"},
        )

        assert response.status_code == 400

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_statistical_tests_vizblocks_unknown_type_error(self, client, users, protocol):
        set_logged_user(client, users["admin"])
        indicator = self._create_indicator(protocol)

        response = client.put(
            url_for(
                "calculatrice.update_indicator_statistical_tests_viz_blocks",
                indicator_id=indicator.id_indicator,
            ),
            json=[{"title": "foobar", "type": "unknown_enum_value"}],
        )

        assert response.status_code == 400
        assert "type" in response.json["0"]


class TestGetRerenceTables:
    @pytest.mark.usefixtures("calculatrice_permissions", "reference_tables")
    def test_get_reftables(self, client, users):
        set_logged_user(client, users["admin"])
        response = client.get(url_for("calculatrice.get_reference_tables"))
        assert response.status_code == 200

        reftables_codes = [rt["code"] for rt in response.json]
        assert len(reftables_codes) == 3
        assert "indices_he" in reftables_codes
        assert "indices_ht" in reftables_codes
        assert "valeurs_abondance" in reftables_codes

        reftable_he = next(rt for rt in response.json if rt["code"] == "indices_he")
        assert (
            reftable_he["description"]
            == "Tableau de référence avec indices de référence par espèce pour HE"
        )

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_get_empty_reftables_list(self, client, users):
        set_logged_user(client, users["admin"])
        response = client.get(url_for("calculatrice.get_reference_tables"))
        assert response.status_code == 200
        assert response.json == []

    def test_error_endpoint_requires_login(self, client):
        logout_user()
        response = client.get(url_for("calculatrice.get_reference_tables"))
        assert response.status_code == 401

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_error_needs_permission(self, client, users):
        set_logged_user(client, users["gestionnaire"])
        response = client.get(url_for("calculatrice.get_reference_tables"))
        assert response.status_code == 403


class TestGetReferenceTableData:
    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_get_reftable_data(self, client, users, reference_tables):
        reftable = reference_tables["indices_he"]
        set_logged_user(client, users["gestionnaire"])
        response = client.get(
            url_for(
                "calculatrice.get_reference_table_data",
                reftable_id=reftable.id_reference_table,
            )
        )
        assert response.status_code == 200
        assert response.mimetype == "text/plain"
        assert response.text == reftable.data

    def test_get_reftable_data_login_required_error(self, client, reference_tables):
        reftable = reference_tables["indices_he"]
        logout_user()
        response = client.get(
            url_for(
                "calculatrice.get_reference_table_data",
                reftable_id=reftable.id_reference_table,
            )
        )
        assert response.status_code == 401

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_get_reftable_data_needs_permission_error(self, client, users, reference_tables):
        reftable = reference_tables["indices_he"]
        set_logged_user(client, users["public"])
        response = client.get(
            url_for(
                "calculatrice.get_reference_table_data",
                reftable_id=reftable.id_reference_table,
            )
        )
        assert response.status_code == 403

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_get_reftable_data_not_found_error(self, client, users):
        set_logged_user(client, users["gestionnaire"])
        response = client.get(url_for("calculatrice.get_reference_table_data", reftable_id=999999))
        assert response.status_code == 404


class TestCreateReferenceTable:
    @staticmethod
    def _get_payload(
        name: Optional[str] = "My ref table",
        description: Optional[str] = "My ref table description",
        code: Optional[str] = "my_table",
        file=None,
        encoding: Optional[str] = "utf-8",
        separator: Optional[str] = ",",
    ):
        if file is None:
            filename = Path(__file__).parent.parent / "./migrations/data/indices_he.csv"
            file = (open(filename, "rb"), "indices_he.csv")
        fields = {}
        if name is not None:
            fields["name"] = name
        if description is not None:
            fields["description"] = description
        if code is not None:
            fields["code"] = code
        if encoding is not None:
            fields["encoding"] = encoding
        if separator is not None:
            fields["separator"] = separator
        return {
            "file": file,
            "fields": json.dumps(fields),
        }

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_create_reftable(self, client, users):
        set_logged_user(client, users["admin"])
        payload = self._get_payload()
        response = client.post(
            url_for("calculatrice.create_reference_table"),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )

        assert response.status_code == 201
        reftable = response.json
        assert "name" in reftable
        assert reftable["name"] == "My ref table"
        assert "description" in reftable
        assert reftable["description"] == "My ref table description"
        assert "code" in reftable
        assert reftable["code"] == "my_table"

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_create_reftable_without_description(self, client, users):
        set_logged_user(client, users["admin"])
        payload = self._get_payload(description=None)
        response = client.post(
            url_for("calculatrice.create_reference_table"),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )

        assert response.status_code == 201
        assert response.json["description"] is None

    @pytest.mark.usefixtures("calculatrice_permissions", "users")
    def test_create_reftable_login_required_error(self, client):
        logout_user()
        payload = self._get_payload()
        response = client.post(
            url_for("calculatrice.create_reference_table"),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )
        assert response.status_code == 401

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_create_reftable_needs_create_permission_error(self, client, users):
        set_logged_user(client, users["gestionnaire"])
        payload = self._get_payload()
        response = client.post(
            url_for("calculatrice.create_reference_table"),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )
        assert response.status_code == 403

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_create_indicator_missing_name_error(self, client, users):
        set_logged_user(client, users["admin"])
        payload = self._get_payload(name=None)
        response = client.post(
            url_for("calculatrice.create_reference_table"),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )
        assert response.status_code == 400
        assert "name" in response.json

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_create_reftable_duplicate_code_error(self, client, users, reference_tables):
        existing_code = reference_tables["indices_he"].code
        set_logged_user(client, users["admin"])
        payload = self._get_payload(name="Another reftable", code=existing_code)
        response = client.post(
            url_for("calculatrice.create_reference_table"),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )
        assert response.status_code == 400
        assert "code" in response.json

    @pytest.mark.usefixtures("calculatrice_permissions")
    @pytest.mark.parametrize(
        "invalid_code",
        [
            "1_starts_with_digit",
            "_starts_with_underscore",
            "has space",
            "has-dash",
            "has.dot",
            "",
        ],
    )
    def test_create_reftable_invalid_code_format_error(self, client, users, invalid_code):
        set_logged_user(client, users["admin"])
        payload = self._get_payload(code=invalid_code)
        response = client.post(
            url_for("calculatrice.create_reference_table"),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )
        assert response.status_code == 400
        assert "code" in response.json

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_create_reftable_valid_code_with_digits_and_underscore(self, client, users):
        set_logged_user(client, users["admin"])
        payload = self._get_payload(code="valid_code_2")
        response = client.post(
            url_for("calculatrice.create_reference_table"),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )
        assert response.status_code == 201

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_create_reftable_normalizes_semicolon_separator(self, client, users):
        set_logged_user(client, users["admin"])
        payload = self._get_payload(
            file=(BytesIO(b"cdnom;indice_he\n81610;9\n"), "reftable.csv"), separator=";"
        )
        response = client.post(
            url_for("calculatrice.create_reference_table"),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )
        assert response.status_code == 201
        created = db.session.execute(select(ReferenceTable).filter_by(code="my_table")).scalar_one()
        assert created.data == "cdnom,indice_he\n81610,9\n"

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_create_reftable_decodes_latin1_encoding(self, client, users):
        set_logged_user(client, users["admin"])
        payload = self._get_payload(
            file=(BytesIO("nom,valeur\nélevé,1\n".encode("iso-8859-1")), "reftable.csv"),
            encoding="latin-1",
        )
        response = client.post(
            url_for("calculatrice.create_reference_table"),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )
        assert response.status_code == 201
        created = db.session.execute(select(ReferenceTable).filter_by(code="my_table")).scalar_one()
        assert created.data == "nom,valeur\nélevé,1\n"

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_create_reftable_unable_to_decode_error(self, client, users):
        set_logged_user(client, users["admin"])
        payload = self._get_payload(
            file=(BytesIO("élevé".encode("iso-8859-1")), "reftable.csv"), encoding="utf-8"
        )
        response = client.post(
            url_for("calculatrice.create_reference_table"),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )
        assert response.status_code == 400
        assert "file" in response.json

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_create_reftable_value_too_long_error(self, client, users):
        set_logged_user(client, users["admin"])
        times = REFERENCE_TABLE_MAX_VALUE_LENGTH + 1
        payload = self._get_payload(
            file=(BytesIO(f"cdnom,indice_he\n{'a' * times},9\n".encode()), "reftable.csv")
        )
        response = client.post(
            url_for("calculatrice.create_reference_table"),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )
        assert response.status_code == 400
        assert response.json == {
            "file": [
                "Certaines valeurs sont trop longues. "
                f"La limite est de {REFERENCE_TABLE_MAX_VALUE_LENGTH} caractères."
            ]
        }

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_create_reftable_file_too_large_error(self, client, users):
        set_logged_user(client, users["admin"])
        placeholder = b"81610,9\n"
        times = REFERENCE_TABLE_MAX_FILE_SIZE // len(placeholder)
        oversized_content = b"cdnom,indice_he\n" + placeholder * (times + 1)
        payload = self._get_payload(file=(BytesIO(oversized_content), "reftable.csv"))
        response = client.post(
            url_for("calculatrice.create_reference_table"),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )
        assert response.status_code == 400
        assert "file" in response.json
        assert "Le fichier est trop volumineux" in response.json["file"][0]

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_create_reftable_missing_encoding_error(self, client, users):
        set_logged_user(client, users["admin"])
        payload = self._get_payload(encoding=None)
        response = client.post(
            url_for("calculatrice.create_reference_table"),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )
        assert response.status_code == 400
        assert "encoding" in response.json

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_create_reftable_missing_separator_error(self, client, users):
        set_logged_user(client, users["admin"])
        payload = self._get_payload(separator=None)
        response = client.post(
            url_for("calculatrice.create_reference_table"),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )
        assert response.status_code == 400
        assert "separator" in response.json

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_create_reftable_invalid_separator_error(self, client, users):
        set_logged_user(client, users["admin"])
        payload = self._get_payload(file=(BytesIO(b"a,b\n1,2\n"), "reftable.csv"), separator="|")
        response = client.post(
            url_for("calculatrice.create_reference_table"),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )
        assert response.status_code == 400
        assert "separator" in response.json


class TestEditReferenceTable:
    @staticmethod
    def _get_payload(
        name: Optional[str] = "Updated name",
        description: Optional[str] = "Updated description",
        code: Optional[str] = None,
        file=None,
        encoding: Optional[str] = "utf-8",
        separator: Optional[str] = ",",
    ):
        fields = {}
        if name is not None:
            fields["name"] = name
        if description is not None:
            fields["description"] = description
        if code is not None:
            fields["code"] = code
        if encoding is not None:
            fields["encoding"] = encoding
        if separator is not None:
            fields["separator"] = separator
        payload = {"fields": json.dumps(fields)}
        if file is not None:
            payload["file"] = file
        return payload

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_reftable(self, client, users, reference_tables):
        reftable = reference_tables["indices_he"]
        set_logged_user(client, users["admin"])
        payload = self._get_payload()
        response = client.put(
            url_for("calculatrice.edit_reference_table", reftable_id=reftable.id_reference_table),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )

        assert response.status_code == 200
        assert response.json["name"] == "Updated name"
        assert response.json["description"] == "Updated description"
        assert response.json["code"] == reftable.code

        updated = db.session.get(ReferenceTable, reftable.id_reference_table)
        assert updated.name == "Updated name"
        assert updated.description == "Updated description"
        assert updated.code == reftable.code
        assert updated.data == reftable.data

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_reftable_keeps_description_when_not_provided(
        self, client, users, reference_tables
    ):
        reftable = reference_tables["indices_he"]
        original_description = reftable.description
        set_logged_user(client, users["admin"])
        payload = self._get_payload(description=None)
        response = client.put(
            url_for("calculatrice.edit_reference_table", reftable_id=reftable.id_reference_table),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )

        assert response.status_code == 200
        assert response.json["description"] == original_description
        updated = db.session.get(ReferenceTable, reftable.id_reference_table)
        assert updated.description == original_description

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_reftable_with_new_file(self, client, users, reference_tables):
        reftable = reference_tables["indices_he"]
        original_data = reftable.data
        set_logged_user(client, users["admin"])
        filename = Path(__file__).parent.parent / "./migrations/data/indices_ht.csv"
        expected_data = filename.read_text()
        datafile = open(filename, "rb")
        payload = self._get_payload(file=(datafile, "indices_ht.csv"))
        response = client.put(
            url_for("calculatrice.edit_reference_table", reftable_id=reftable.id_reference_table),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )

        assert response.status_code == 200
        updated = db.session.get(ReferenceTable, reftable.id_reference_table)
        assert updated.name == "Updated name"
        assert updated.data == expected_data
        assert updated.data != original_data

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_reftable_ignores_code(self, client, users, reference_tables):
        reftable = reference_tables["indices_he"]
        original_code = reftable.code
        set_logged_user(client, users["admin"])
        payload = self._get_payload(code="not_allowed")
        response = client.put(
            url_for("calculatrice.edit_reference_table", reftable_id=reftable.id_reference_table),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )

        assert response.status_code == 400
        assert "code" in response.json
        updated = db.session.get(ReferenceTable, reftable.id_reference_table)
        assert updated.code == original_code

    @pytest.mark.usefixtures("calculatrice_permissions", "users")
    def test_edit_reftable_login_required_error(self, client, reference_tables):
        reftable = reference_tables["indices_he"]
        logout_user()
        payload = self._get_payload()
        response = client.put(
            url_for("calculatrice.edit_reference_table", reftable_id=reftable.id_reference_table),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )
        assert response.status_code == 401

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_reftable_needs_update_permission_error(self, client, users, reference_tables):
        reftable = reference_tables["indices_he"]
        set_logged_user(client, users["gestionnaire"])
        payload = self._get_payload()
        response = client.put(
            url_for("calculatrice.edit_reference_table", reftable_id=reftable.id_reference_table),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )
        assert response.status_code == 403

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_reftable_missing_name_error(self, client, users, reference_tables):
        reftable = reference_tables["indices_he"]
        set_logged_user(client, users["admin"])
        payload = self._get_payload(name=None)
        response = client.put(
            url_for("calculatrice.edit_reference_table", reftable_id=reftable.id_reference_table),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )
        assert response.status_code == 400
        assert "name" in response.json

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_reftable_not_found_error(self, client, users):
        set_logged_user(client, users["admin"])
        payload = self._get_payload()
        response = client.put(
            url_for("calculatrice.edit_reference_table", reftable_id=999999),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )
        assert response.status_code == 404

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_reftable_normalizes_semicolon_separator(self, client, users, reference_tables):
        reftable = reference_tables["indices_he"]
        set_logged_user(client, users["admin"])
        payload = self._get_payload(
            file=(BytesIO(b"cdnom;indice_he\n81610;9\n"), "reftable.csv"), separator=";"
        )
        response = client.put(
            url_for("calculatrice.edit_reference_table", reftable_id=reftable.id_reference_table),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )

        assert response.status_code == 200
        updated = db.session.get(ReferenceTable, reftable.id_reference_table)
        assert updated.data == "cdnom,indice_he\n81610,9\n"

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_reftable_wrong_encoding_error(self, client, users, reference_tables):
        reftable = reference_tables["indices_he"]
        set_logged_user(client, users["admin"])
        payload = self._get_payload(file=(BytesIO("élevé".encode("iso-8859-1")), "reftable.csv"))
        response = client.put(
            url_for("calculatrice.edit_reference_table", reftable_id=reftable.id_reference_table),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )
        assert response.status_code == 400
        assert "file" in response.json

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_reftable_value_too_long_error(self, client, users, reference_tables):
        reftable = reference_tables["indices_he"]
        set_logged_user(client, users["admin"])
        times = REFERENCE_TABLE_MAX_VALUE_LENGTH + 1
        payload = self._get_payload(
            file=(BytesIO(f"cdnom,indice_he\n{'a' * times},9\n".encode()), "reftable.csv")
        )
        response = client.put(
            url_for("calculatrice.edit_reference_table", reftable_id=reftable.id_reference_table),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )
        assert response.status_code == 400
        assert response.json == {
            "file": [
                "Certaines valeurs sont trop longues. "
                f"La limite est de {REFERENCE_TABLE_MAX_VALUE_LENGTH} caractères."
            ]
        }

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_reftable_file_too_large_error(self, client, users, reference_tables):
        reftable = reference_tables["indices_he"]
        set_logged_user(client, users["admin"])
        placeholder = b"81610,9\n"
        times = REFERENCE_TABLE_MAX_FILE_SIZE // len(placeholder)
        oversized_content = b"cdnom,indice_he\n" + placeholder * (times + 1)
        payload = self._get_payload(file=(BytesIO(oversized_content), "reftable.csv"))
        response = client.put(
            url_for("calculatrice.edit_reference_table", reftable_id=reftable.id_reference_table),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )
        assert response.status_code == 400
        assert "file" in response.json
        assert "Le fichier est trop volumineux" in response.json["file"][0]

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_reftable_missing_encoding_error(self, client, users, reference_tables):
        reftable = reference_tables["indices_he"]
        set_logged_user(client, users["admin"])
        payload = self._get_payload(encoding=None)
        response = client.put(
            url_for("calculatrice.edit_reference_table", reftable_id=reftable.id_reference_table),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )
        assert response.status_code == 400
        assert "encoding" in response.json

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_reftable_missing_separator_error(self, client, users, reference_tables):
        reftable = reference_tables["indices_he"]
        set_logged_user(client, users["admin"])
        payload = self._get_payload(separator=None)
        response = client.put(
            url_for("calculatrice.edit_reference_table", reftable_id=reftable.id_reference_table),
            data=payload,
            headers=Headers({"Content-Type": "multipart/form-data"}),
        )
        assert response.status_code == 400
        assert "separator" in response.json


class TestEditReferenceTableActiveStatus:
    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_deactivate_reftable(self, client, users, reference_tables):
        reftable = reference_tables["indices_he"]
        assert reftable.active is True
        set_logged_user(client, users["admin"])
        response = client.put(
            url_for(
                "calculatrice.edit_reference_table_active_status",
                reftable_id=reftable.id_reference_table,
            ),
            json={"active": False},
        )
        assert response.status_code == 200
        assert response.json["active"] is False
        updated = db.session.get(ReferenceTable, reftable.id_reference_table)
        assert updated.active is False

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_reactivate_reftable(self, client, users, reference_tables):
        reftable = reference_tables["indices_he"]
        with db.session.begin_nested():
            reftable.active = False
        set_logged_user(client, users["admin"])
        response = client.put(
            url_for(
                "calculatrice.edit_reference_table_active_status",
                reftable_id=reftable.id_reference_table,
            ),
            json={"active": True},
        )
        assert response.status_code == 200
        assert response.json["active"] is True
        updated = db.session.get(ReferenceTable, reftable.id_reference_table)
        assert updated.active is True

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_reference_table_active_status_does_not_detach_indicators(
        self, client, users, reference_tables, protocol_with_indicators
    ):
        reftable = reference_tables["indices_he"]
        indicator = protocol_with_indicators["indicators"][0]
        with db.session.begin_nested():
            indicator.reference_tables = [reftable]
        set_logged_user(client, users["admin"])
        response = client.put(
            url_for(
                "calculatrice.edit_reference_table_active_status",
                reftable_id=reftable.id_reference_table,
            ),
            json={"active": False},
        )
        assert response.status_code == 200
        db.session.refresh(indicator)
        assert [rt.id_reference_table for rt in indicator.reference_tables] == [
            reftable.id_reference_table
        ]

    @pytest.mark.usefixtures("calculatrice_permissions", "users")
    def test_edit_reference_table_active_status_login_required_error(
        self, client, reference_tables
    ):
        reftable = reference_tables["indices_he"]
        logout_user()
        response = client.put(
            url_for(
                "calculatrice.edit_reference_table_active_status",
                reftable_id=reftable.id_reference_table,
            ),
            json={"active": False},
        )
        assert response.status_code == 401

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_reference_table_active_status_needs_update_permission_error(
        self, client, users, reference_tables
    ):
        reftable = reference_tables["indices_he"]
        set_logged_user(client, users["gestionnaire"])
        response = client.put(
            url_for(
                "calculatrice.edit_reference_table_active_status",
                reftable_id=reftable.id_reference_table,
            ),
            json={"active": False},
        )
        assert response.status_code == 403

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_reference_table_active_status_not_found_error(self, client, users):
        set_logged_user(client, users["admin"])
        response = client.put(
            url_for("calculatrice.edit_reference_table_active_status", reftable_id=999999),
            json={"active": False},
        )
        assert response.status_code == 404

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_reference_table_active_status_requires_boolean(
        self, client, users, reference_tables
    ):
        reftable = reference_tables["indices_he"]
        set_logged_user(client, users["admin"])
        response = client.put(
            url_for(
                "calculatrice.edit_reference_table_active_status",
                reftable_id=reftable.id_reference_table,
            ),
            json={"active": "not-a-boolean"},
        )
        assert response.status_code == 400
        assert "active" in response.json
        updated = db.session.get(ReferenceTable, reftable.id_reference_table)
        assert updated.active is True

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_edit_reference_table_active_status_missing_field_error(
        self, client, users, reference_tables
    ):
        reftable = reference_tables["indices_he"]
        set_logged_user(client, users["admin"])
        response = client.put(
            url_for(
                "calculatrice.edit_reference_table_active_status",
                reftable_id=reftable.id_reference_table,
            ),
            json={},
        )
        assert response.status_code == 400
        assert "active" in response.json


class TestDeleteReferenceTable:
    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_delete_reftable(self, client, users, reference_tables):
        reftable = reference_tables["indices_he"]
        set_logged_user(client, users["admin"])
        response = client.delete(
            url_for("calculatrice.delete_reference_table", reftable_id=reftable.id_reference_table)
        )
        assert response.status_code == 204
        assert db.session.get(ReferenceTable, reftable.id_reference_table) is None

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_delete_reftable_attached_to_indicator_error(
        self, client, users, reference_tables, protocol_with_indicators
    ):
        reftable = reference_tables["indices_he"]
        indicator = protocol_with_indicators["indicators"][0]
        with db.session.begin_nested():
            indicator.reference_tables = [reftable]
        set_logged_user(client, users["admin"])
        response = client.delete(
            url_for("calculatrice.delete_reference_table", reftable_id=reftable.id_reference_table)
        )
        assert response.status_code == 400
        assert "referenceTable" in response.json
        assert db.session.get(ReferenceTable, reftable.id_reference_table) is not None

    @pytest.mark.usefixtures("calculatrice_permissions", "users")
    def test_delete_reftable_login_required_error(self, client, reference_tables):
        reftable = reference_tables["indices_he"]
        logout_user()
        response = client.delete(
            url_for("calculatrice.delete_reference_table", reftable_id=reftable.id_reference_table)
        )
        assert response.status_code == 401

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_delete_reftable_needs_delete_permission_error(self, client, users, reference_tables):
        reftable = reference_tables["indices_he"]
        set_logged_user(client, users["gestionnaire"])
        response = client.delete(
            url_for("calculatrice.delete_reference_table", reftable_id=reftable.id_reference_table)
        )
        assert response.status_code == 403

    @pytest.mark.usefixtures("calculatrice_permissions")
    def test_delete_reftable_not_found_error(self, client, users):
        set_logged_user(client, users["admin"])
        response = client.delete(url_for("calculatrice.delete_reference_table", reftable_id=999999))
        assert response.status_code == 404
