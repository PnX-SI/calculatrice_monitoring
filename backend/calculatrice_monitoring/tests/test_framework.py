from datetime import date
from decimal import Decimal

import pytest

from calculatrice_monitoring.framework import (
    EntityTree,
    IndicatorFrameworkError,
    PropertyCollection,
    PropertyValue,
    ProtocolConfig,
    Scope,
    create_monitoring_collection,
    gn_add,
    gn_divide,
    gn_mean,
    gn_median,
    gn_multiply,
    gn_substract,
    gn_sum,
)


def _site_dict(id_base_site, id_sites_group):
    return {
        "id_base_site": id_base_site,
        "base_site_name": f"Site {id_base_site}",
        "id_sites_group": id_sites_group,
        "specifics": {"superficie_mètres_carrés": 10},
    }


def _visit_dict(id_base_visit, id_base_site):
    return {
        "id_base_visit": id_base_visit,
        "visit_date_min": date(2023, 6, 1),
        "id_base_site": id_base_site,
        "specifics": {"durée_secondes": 600},
    }


def _observation_dict(id_observation, id_base_visit):
    return {
        "id_observation": id_observation,
        "cd_nom": 1111,
        "id_base_visit": id_base_visit,
        "specifics": {"abondance": "4"},
    }


def _get_test_entities():
    return EntityTree(
        group={"id_sites_group": 1, "sites_group_name": "group 1"},
        sites=[{"id_base_site": 1, "base_site_name": "site 1", "id_sites_group": 1}],
        visits=[
            {
                "id_base_visit": 1,
                "visit_date_min": date(2023, 5, 1),
                "id_base_site": 1,
                "specifics": {
                    "duration_1": 15,
                    "duration_2": 45,
                },
            },
            {
                "id_base_visit": 2,
                "visit_date_min": date(2023, 5, 1),
                "id_base_site": 1,
                "specifics": {
                    "duration_1": 20,
                    "duration_2": 45,
                },
            },
            {
                "id_base_visit": 3,
                "visit_date_min": date(2023, 5, 1),
                "id_base_site": 1,
                "specifics": {
                    "duration_1": 10,
                    "duration_2": 35,
                },
            },
        ],
        observations=[],
    )


class TestEntityTree:
    def test_create_entity_tree(self):
        group = {
            "id_sites_group": 1,
            "sites_group_name": "Group 1",
        }
        sites = [
            _site_dict(id_base_site=1, id_sites_group=1),
            _site_dict(id_base_site=2, id_sites_group=1),
            _site_dict(id_base_site=3, id_sites_group=1),
        ]
        visits = [
            _visit_dict(id_base_visit=1, id_base_site=1),
            _visit_dict(id_base_visit=2, id_base_site=1),
            _visit_dict(id_base_visit=3, id_base_site=2),
            _visit_dict(id_base_visit=4, id_base_site=2),
            _visit_dict(id_base_visit=5, id_base_site=3),
        ]
        observations = [
            _observation_dict(id_observation=1, id_base_visit=2),
            _observation_dict(id_observation=2, id_base_visit=2),
            _observation_dict(id_observation=3, id_base_visit=2),
        ]

        entity_tree = EntityTree(group, sites, visits, observations)

        # assert counts of entities
        assert len(entity_tree.sites) == 3
        assert len(entity_tree.visits) == 5
        assert len(entity_tree.observations) == 3
        # assert IDs
        assert entity_tree.group.id == 1
        site_ids = [site.id for site in entity_tree.sites]
        for site_id in [1, 2, 3]:
            assert site_id in site_ids
        visit_ids = [visit.id for visit in entity_tree.visits]
        for visit_id in [1, 2, 3, 4, 5]:
            assert visit_id in visit_ids
        observation_ids = [observation.id for observation in entity_tree.observations]
        for observation_id in [1, 2, 3]:
            assert observation_id in observation_ids
        # assert related entities
        site = list(filter(lambda x: x.id == 1, entity_tree.sites))[0]
        visit = list(filter(lambda x: x.id == 2, entity_tree.visits))[0]
        observation = list(filter(lambda x: x.id == 1, entity_tree.observations))[0]
        assert visit.site == site
        assert observation.site == site
        assert observation.visit == visit

    def test_unicity_check_on_site_ids(self):
        group = {"id_sites_group": 1}
        sites = [
            _site_dict(id_base_site=1, id_sites_group=1),
            _site_dict(id_base_site=2, id_sites_group=1),
            _site_dict(id_base_site=2, id_sites_group=1),
        ]

        with pytest.raises(
            IndicatorFrameworkError, match="EntityTree: a Site with ID 2 already exists"
        ):
            EntityTree(group=group, sites=sites, visits=[], observations=[])

    def test_unicity_check_on_visit_ids(self):
        group = {"id_sites_group": 1}
        sites = [
            _site_dict(id_base_site=1, id_sites_group=1),
        ]
        visits = [
            _visit_dict(id_base_visit=1, id_base_site=1),
            _visit_dict(id_base_visit=2, id_base_site=1),
            _visit_dict(id_base_visit=2, id_base_site=1),
        ]

        with pytest.raises(
            IndicatorFrameworkError, match="EntityTree: a Visit with ID 2 already exists"
        ):
            EntityTree(group=group, sites=sites, visits=visits, observations=[])

    def test_unicity_check_on_observation_ids(self):
        group = {"id_sites_group": 1}
        sites = [
            _site_dict(id_base_site=1, id_sites_group=1),
        ]
        visits = [
            _visit_dict(id_base_visit=1, id_base_site=1),
        ]
        observations = [
            _observation_dict(id_observation=1, id_base_visit=1),
            _observation_dict(id_observation=2, id_base_visit=1),
            _observation_dict(id_observation=2, id_base_visit=1),
        ]

        with pytest.raises(
            IndicatorFrameworkError, match="EntityTree: an Observation with ID 2 already exists"
        ):
            EntityTree(group=group, sites=sites, visits=visits, observations=observations)


class TestCreateMonitoringCollection:
    def test_create_monitoring_collection(self):
        protocol_config = ProtocolConfig(
            sites_group=[], site=[], visit=["duration_1", "duration_2"], observation=[]
        )
        entity_tree = _get_test_entities()
        visits = entity_tree.visits

        collection_visites = create_monitoring_collection(
            protocol_config, entities=visits, scope=Scope.VISIT
        )

        assert collection_visites.scope is Scope.VISIT
        assert getattr(collection_visites, "duration_1", None) is not None
        collection_durations_1 = collection_visites.duration_1
        assert getattr(collection_visites, "duration_2", None) is not None
        assert collection_durations_1.scope is Scope.VISIT
        assert len(collection_durations_1.values) == 3
        assert [v.value for v in collection_durations_1.values] == [15, 20, 10]
        first_value_entity = collection_durations_1.values[0].entity
        assert first_value_entity is visits[0]

    def test_it_handles_missing_values(self):
        protocol_config = ProtocolConfig(
            sites_group=[], site=[], visit=["duration_1", "duration_2"], observation=[]
        )
        entity_tree = _get_test_entities()
        visits = entity_tree.visits
        delattr(visits[1], "duration_1")
        delattr(visits[2], "duration_2")

        collection_visites = create_monitoring_collection(
            protocol_config, entities=visits, scope=Scope.VISIT
        )

        assert getattr(collection_visites, "duration_1", None) is not None
        collection_durations_1 = collection_visites.duration_1
        assert len(collection_durations_1.values) == 3
        assert [v.value for v in collection_durations_1.values] == [15, None, 10]

        assert getattr(collection_visites, "duration_2", None) is not None
        collection_durations_2 = collection_visites.duration_2
        assert len(collection_durations_2.values) == 3
        assert [v.value for v in collection_durations_2.values] == [45, 45, None]


def get_value_by_entity_id(collection, entity_id):
    for prop_value in collection.values:
        if prop_value.entity.id == entity_id:
            return prop_value
    raise Exception(f"property value not found for entity with ID {entity_id}")


class TestGnAdd:
    def test_gn_add(self):
        protocol_config = ProtocolConfig(
            sites_group=[], site=[], visit=["duration_1", "duration_2"], observation=[]
        )
        entity_tree = _get_test_entities()
        visits = entity_tree.visits
        collection_visites = create_monitoring_collection(
            protocol_config, entities=visits, scope=Scope.VISIT
        )
        collection_durations_1 = collection_visites.duration_1
        collection_durations_2 = collection_visites.duration_2

        collection_durations_totales = gn_add(collection_durations_1, collection_durations_2)

        assert len(collection_durations_totales.values) == 3
        assert [v.value for v in collection_durations_totales.values] == [60, 65, 45]
        prop_value_1 = get_value_by_entity_id(collection_durations_totales, entity_id=1)
        assert prop_value_1.value == 60
        prop_value_2 = get_value_by_entity_id(collection_durations_totales, entity_id=2)
        assert prop_value_2.value == 65
        prop_value_3 = get_value_by_entity_id(collection_durations_totales, entity_id=3)
        assert prop_value_3.value == 45

    def test_both_collections_should_hold_same_entities_error(self):
        entity_tree = EntityTree(
            group={"id_sites_group": 1},
            sites=[
                {"id_base_site": 1, "id_sites_group": 1},
                {"id_base_site": 2, "id_sites_group": 1},
                {"id_base_site": 3, "id_sites_group": 1},
            ],
            visits=[],
            observations=[],
        )
        [site_1, site_2, site_3] = entity_tree.sites
        average_value_sites_2023 = PropertyCollection(
            [
                PropertyValue(value=10, entity=site_1),
                PropertyValue(value=20, entity=site_2),
            ]
        )
        average_value_sites_2024 = PropertyCollection(
            [
                PropertyValue(value=11, entity=site_1),
                PropertyValue(value=22, entity=site_2),
                PropertyValue(value=33, entity=site_3),
            ]
        )

        with pytest.raises(IndicatorFrameworkError, match="should hold the same entities"):
            gn_add(average_value_sites_2023, average_value_sites_2024)

    def test_both_collections_should_have_same_scope_error(self):
        entity_tree = _get_test_entities()
        sites_property = PropertyCollection([PropertyValue(value=10, entity=entity_tree.sites[0])])
        visits_property = PropertyCollection(
            [PropertyValue(value=10, entity=visit) for visit in entity_tree.visits]
        )
        with pytest.raises(IndicatorFrameworkError, match="should have the same scope"):
            gn_add(sites_property, visits_property)

    def test_it_handles_entities_in_different_orders(self):
        entity_tree = _get_test_entities()
        visits = entity_tree.visits

        visit_durations_1 = PropertyCollection(
            [
                PropertyValue(value=10, entity=visits[0]),
                PropertyValue(value=30, entity=visits[2]),
                PropertyValue(value=20, entity=visits[1]),
            ]
        )
        visit_durations_2 = PropertyCollection(
            [
                PropertyValue(value=3, entity=visits[2]),
                PropertyValue(value=2, entity=visits[1]),
                PropertyValue(value=1, entity=visits[0]),
            ]
        )

        visit_total_durations = gn_add(visit_durations_1, visit_durations_2)

        assert len(visit_total_durations.values) == 3
        prop_value_1 = get_value_by_entity_id(visit_total_durations, entity_id=1)
        assert prop_value_1.value == 11
        prop_value_2 = get_value_by_entity_id(visit_total_durations, entity_id=2)
        assert prop_value_2.value == 22
        prop_value_3 = get_value_by_entity_id(visit_total_durations, entity_id=3)
        assert prop_value_3.value == 33

    def test_it_handles_missing_values(self):
        entity_tree = _get_test_entities()
        visits = entity_tree.visits
        visit_durations_1 = PropertyCollection(
            [
                PropertyValue(value=10, entity=visits[0]),
                PropertyValue(value=20, entity=visits[1]),
                PropertyValue(value=None, entity=visits[2]),
            ]
        )
        visit_durations_2 = PropertyCollection(
            [
                PropertyValue(value=1, entity=visits[0]),
                PropertyValue(value=None, entity=visits[1]),
                PropertyValue(value=3, entity=visits[2]),
            ]
        )

        visit_total_durations = gn_add(visit_durations_1, visit_durations_2)

        assert len(visit_total_durations.values) == 3
        prop_value_1 = get_value_by_entity_id(visit_total_durations, entity_id=1)
        assert prop_value_1.value == 11
        prop_value_2 = get_value_by_entity_id(visit_total_durations, entity_id=2)
        assert prop_value_2.value is None
        prop_value_3 = get_value_by_entity_id(visit_total_durations, entity_id=3)
        assert prop_value_3.value is None

    def test_it_handles_floats_and_numbers_as_strings(self):
        entity_tree = _get_test_entities()
        visits = entity_tree.visits
        visit_durations_1 = PropertyCollection(
            [
                PropertyValue(value="10.05", entity=visits[0]),
                PropertyValue(value=10.05, entity=visits[1]),
                PropertyValue(value=10.05, entity=visits[2]),
            ]
        )
        visit_durations_2 = PropertyCollection(
            [
                PropertyValue(value=20.952, entity=visits[0]),
                PropertyValue(value="20.952", entity=visits[1]),
                PropertyValue(value=20.952, entity=visits[2]),
            ]
        )

        visit_total_durations = gn_add(visit_durations_1, visit_durations_2)

        assert len(visit_total_durations.values) == 3
        for prop_value in visit_total_durations.values:
            assert prop_value.value == Decimal("31.002")

    def test_value_should_be_number_error(self):
        entity_tree = _get_test_entities()
        visits = entity_tree.visits
        visit_durations_1 = PropertyCollection(
            [
                PropertyValue(value="foo", entity=visits[0]),
            ]
        )
        visit_durations_2 = PropertyCollection(
            [
                PropertyValue(value=10, entity=visits[0]),
            ]
        )
        with pytest.raises(IndicatorFrameworkError, match="must be numbers"):
            gn_add(visit_durations_1, visit_durations_2)

        visit_durations_3 = PropertyCollection(
            [
                PropertyValue(value=10, entity=visits[0]),
            ]
        )
        visit_durations_4 = PropertyCollection(
            [
                PropertyValue(value="bar", entity=visits[0]),
            ]
        )
        with pytest.raises(IndicatorFrameworkError, match="must be numbers"):
            gn_add(visit_durations_3, visit_durations_4)


class TestGnSubstract:
    def test_gn_substract(self):
        protocol_config = ProtocolConfig(
            sites_group=[], site=[], visit=["duration_1", "duration_2"], observation=[]
        )
        entity_tree = _get_test_entities()
        visits = entity_tree.visits
        collection_visites = create_monitoring_collection(
            protocol_config, entities=visits, scope=Scope.VISIT
        )
        collection_durations_1 = collection_visites.duration_1
        collection_durations_2 = collection_visites.duration_2

        collection_differences = gn_substract(collection_durations_1, collection_durations_2)

        assert len(collection_differences.values) == 3
        assert [v.value for v in collection_differences.values] == [-30, -25, -25]
        prop_value_1 = get_value_by_entity_id(collection_differences, entity_id=1)
        assert prop_value_1.value == -30
        prop_value_2 = get_value_by_entity_id(collection_differences, entity_id=2)
        assert prop_value_2.value == -25
        prop_value_3 = get_value_by_entity_id(collection_differences, entity_id=3)
        assert prop_value_3.value == -25

    def test_both_collections_should_hold_same_entities_error(self):
        entity_tree = EntityTree(
            group={"id_sites_group": 1},
            sites=[
                {"id_base_site": 1, "id_sites_group": 1},
                {"id_base_site": 2, "id_sites_group": 1},
                {"id_base_site": 3, "id_sites_group": 1},
            ],
            visits=[],
            observations=[],
        )
        [site_1, site_2, site_3] = entity_tree.sites
        average_value_sites_2023 = PropertyCollection(
            [
                PropertyValue(value=10, entity=site_1),
                PropertyValue(value=20, entity=site_2),
            ]
        )
        average_value_sites_2024 = PropertyCollection(
            [
                PropertyValue(value=11, entity=site_1),
                PropertyValue(value=22, entity=site_2),
                PropertyValue(value=33, entity=site_3),
            ]
        )

        with pytest.raises(IndicatorFrameworkError, match="should hold the same entities"):
            gn_substract(average_value_sites_2023, average_value_sites_2024)

    def test_both_collections_should_have_same_scope_error(self):
        entity_tree = _get_test_entities()
        sites_property = PropertyCollection([PropertyValue(value=10, entity=entity_tree.sites[0])])
        visits_property = PropertyCollection(
            [PropertyValue(value=10, entity=visit) for visit in entity_tree.visits]
        )
        with pytest.raises(IndicatorFrameworkError, match="should have the same scope"):
            gn_substract(sites_property, visits_property)

    def test_it_handles_entities_in_different_orders(self):
        entity_tree = _get_test_entities()
        visits = entity_tree.visits

        visit_durations_1 = PropertyCollection(
            [
                PropertyValue(value=10, entity=visits[0]),
                PropertyValue(value=30, entity=visits[2]),
                PropertyValue(value=20, entity=visits[1]),
            ]
        )
        visit_durations_2 = PropertyCollection(
            [
                PropertyValue(value=3, entity=visits[2]),
                PropertyValue(value=2, entity=visits[1]),
                PropertyValue(value=1, entity=visits[0]),
            ]
        )

        visit_differences = gn_substract(visit_durations_1, visit_durations_2)

        assert len(visit_differences.values) == 3
        prop_value_1 = get_value_by_entity_id(visit_differences, entity_id=1)
        assert prop_value_1.value == 9
        prop_value_2 = get_value_by_entity_id(visit_differences, entity_id=2)
        assert prop_value_2.value == 18
        prop_value_3 = get_value_by_entity_id(visit_differences, entity_id=3)
        assert prop_value_3.value == 27

    def test_it_handles_missing_values(self):
        entity_tree = _get_test_entities()
        visits = entity_tree.visits
        visit_durations_1 = PropertyCollection(
            [
                PropertyValue(value=10, entity=visits[0]),
                PropertyValue(value=20, entity=visits[1]),
                PropertyValue(value=None, entity=visits[2]),
            ]
        )
        visit_durations_2 = PropertyCollection(
            [
                PropertyValue(value=1, entity=visits[0]),
                PropertyValue(value=None, entity=visits[1]),
                PropertyValue(value=3, entity=visits[2]),
            ]
        )

        visit_differences = gn_substract(visit_durations_1, visit_durations_2)

        assert len(visit_differences.values) == 3
        prop_value_1 = get_value_by_entity_id(visit_differences, entity_id=1)
        assert prop_value_1.value == 9
        prop_value_2 = get_value_by_entity_id(visit_differences, entity_id=2)
        assert prop_value_2.value is None
        prop_value_3 = get_value_by_entity_id(visit_differences, entity_id=3)
        assert prop_value_3.value is None

    def test_it_handles_floats_and_numbers_as_strings(self):
        entity_tree = _get_test_entities()
        visits = entity_tree.visits
        visit_durations_1 = PropertyCollection(
            [
                PropertyValue(value="10.05", entity=visits[0]),
                PropertyValue(value=10.05, entity=visits[1]),
                PropertyValue(value=10.05, entity=visits[2]),
            ]
        )
        visit_durations_2 = PropertyCollection(
            [
                PropertyValue(value=20.952, entity=visits[0]),
                PropertyValue(value="20.952", entity=visits[1]),
                PropertyValue(value=20.952, entity=visits[2]),
            ]
        )

        visit_differences = gn_substract(visit_durations_1, visit_durations_2)

        assert len(visit_differences.values) == 3
        for prop_value in visit_differences.values:
            assert prop_value.value == Decimal("-10.902")

    def test_value_should_be_number_error(self):
        entity_tree = _get_test_entities()
        visits = entity_tree.visits
        visit_durations_1 = PropertyCollection(
            [
                PropertyValue(value="foo", entity=visits[0]),
            ]
        )
        visit_durations_2 = PropertyCollection(
            [
                PropertyValue(value=10, entity=visits[0]),
            ]
        )
        with pytest.raises(IndicatorFrameworkError, match="must be numbers"):
            gn_substract(visit_durations_1, visit_durations_2)

        visit_durations_3 = PropertyCollection(
            [
                PropertyValue(value=10, entity=visits[0]),
            ]
        )
        visit_durations_4 = PropertyCollection(
            [
                PropertyValue(value="bar", entity=visits[0]),
            ]
        )
        with pytest.raises(IndicatorFrameworkError, match="must be numbers"):
            gn_substract(visit_durations_3, visit_durations_4)


class TestGnMultiply:
    def test_gn_multiply(self):
        protocol_config = ProtocolConfig(
            sites_group=[], site=[], visit=["duration_1", "duration_2"], observation=[]
        )
        entity_tree = _get_test_entities()
        visits = entity_tree.visits
        collection_visites = create_monitoring_collection(
            protocol_config, entities=visits, scope=Scope.VISIT
        )
        collection_durations_1 = collection_visites.duration_1
        collection_durations_2 = collection_visites.duration_2

        collection_products = gn_multiply(collection_durations_1, collection_durations_2)

        assert len(collection_products.values) == 3
        assert [v.value for v in collection_products.values] == [675, 900, 350]
        prop_value_1 = get_value_by_entity_id(collection_products, entity_id=1)
        assert prop_value_1.value == 675
        prop_value_2 = get_value_by_entity_id(collection_products, entity_id=2)
        assert prop_value_2.value == 900
        prop_value_3 = get_value_by_entity_id(collection_products, entity_id=3)
        assert prop_value_3.value == 350

    def test_both_collections_should_hold_same_entities_error(self):
        entity_tree = EntityTree(
            group={"id_sites_group": 1},
            sites=[
                {"id_base_site": 1, "id_sites_group": 1},
                {"id_base_site": 2, "id_sites_group": 1},
                {"id_base_site": 3, "id_sites_group": 1},
            ],
            visits=[],
            observations=[],
        )
        [site_1, site_2, site_3] = entity_tree.sites
        average_value_sites_2023 = PropertyCollection(
            [
                PropertyValue(value=10, entity=site_1),
                PropertyValue(value=20, entity=site_2),
            ]
        )
        average_value_sites_2024 = PropertyCollection(
            [
                PropertyValue(value=11, entity=site_1),
                PropertyValue(value=22, entity=site_2),
                PropertyValue(value=33, entity=site_3),
            ]
        )

        with pytest.raises(IndicatorFrameworkError, match="should hold the same entities"):
            gn_multiply(average_value_sites_2023, average_value_sites_2024)

    def test_both_collections_should_have_same_scope_error(self):
        entity_tree = _get_test_entities()
        sites_property = PropertyCollection([PropertyValue(value=10, entity=entity_tree.sites[0])])
        visits_property = PropertyCollection(
            [PropertyValue(value=10, entity=visit) for visit in entity_tree.visits]
        )
        with pytest.raises(IndicatorFrameworkError, match="should have the same scope"):
            gn_multiply(sites_property, visits_property)

    def test_it_handles_entities_in_different_orders(self):
        entity_tree = _get_test_entities()
        visits = entity_tree.visits

        visit_durations_1 = PropertyCollection(
            [
                PropertyValue(value=10, entity=visits[0]),
                PropertyValue(value=30, entity=visits[2]),
                PropertyValue(value=20, entity=visits[1]),
            ]
        )
        visit_durations_2 = PropertyCollection(
            [
                PropertyValue(value=3, entity=visits[2]),
                PropertyValue(value=2, entity=visits[1]),
                PropertyValue(value=1, entity=visits[0]),
            ]
        )

        visit_products = gn_multiply(visit_durations_1, visit_durations_2)

        assert len(visit_products.values) == 3
        prop_value_1 = get_value_by_entity_id(visit_products, entity_id=1)
        assert prop_value_1.value == 10
        prop_value_2 = get_value_by_entity_id(visit_products, entity_id=2)
        assert prop_value_2.value == 40
        prop_value_3 = get_value_by_entity_id(visit_products, entity_id=3)
        assert prop_value_3.value == 90

    def test_it_handles_missing_values(self):
        entity_tree = _get_test_entities()
        visits = entity_tree.visits
        visit_durations_1 = PropertyCollection(
            [
                PropertyValue(value=10, entity=visits[0]),
                PropertyValue(value=20, entity=visits[1]),
                PropertyValue(value=None, entity=visits[2]),
            ]
        )
        visit_durations_2 = PropertyCollection(
            [
                PropertyValue(value=1, entity=visits[0]),
                PropertyValue(value=None, entity=visits[1]),
                PropertyValue(value=3, entity=visits[2]),
            ]
        )

        visit_products = gn_multiply(visit_durations_1, visit_durations_2)

        assert len(visit_products.values) == 3
        prop_value_1 = get_value_by_entity_id(visit_products, entity_id=1)
        assert prop_value_1.value == 10
        prop_value_2 = get_value_by_entity_id(visit_products, entity_id=2)
        assert prop_value_2.value is None
        prop_value_3 = get_value_by_entity_id(visit_products, entity_id=3)
        assert prop_value_3.value is None

    def test_it_handles_floats_and_numbers_as_strings(self):
        entity_tree = _get_test_entities()
        visits = entity_tree.visits
        visit_durations_1 = PropertyCollection(
            [
                PropertyValue(value="10.05", entity=visits[0]),
                PropertyValue(value=10.05, entity=visits[1]),
                PropertyValue(value=10.05, entity=visits[2]),
            ]
        )
        visit_durations_2 = PropertyCollection(
            [
                PropertyValue(value=20.952, entity=visits[0]),
                PropertyValue(value="20.952", entity=visits[1]),
                PropertyValue(value=20.952, entity=visits[2]),
            ]
        )

        visit_products = gn_multiply(visit_durations_1, visit_durations_2)

        assert len(visit_products.values) == 3
        for prop_value in visit_products.values:
            assert prop_value.value == Decimal("210.5676")

    def test_value_should_be_number_error(self):
        entity_tree = _get_test_entities()
        visits = entity_tree.visits
        visit_durations_1 = PropertyCollection(
            [
                PropertyValue(value="foo", entity=visits[0]),
            ]
        )
        visit_durations_2 = PropertyCollection(
            [
                PropertyValue(value=10, entity=visits[0]),
            ]
        )
        with pytest.raises(IndicatorFrameworkError, match="must be numbers"):
            gn_multiply(visit_durations_1, visit_durations_2)

        visit_durations_3 = PropertyCollection(
            [
                PropertyValue(value=10, entity=visits[0]),
            ]
        )
        visit_durations_4 = PropertyCollection(
            [
                PropertyValue(value="bar", entity=visits[0]),
            ]
        )
        with pytest.raises(IndicatorFrameworkError, match="must be numbers"):
            gn_multiply(visit_durations_3, visit_durations_4)


class TestGnDivide:
    def test_gn_divide(self):
        protocol_config = ProtocolConfig(
            sites_group=[], site=[], visit=["duration_1", "duration_2"], observation=[]
        )
        entity_tree = _get_test_entities()
        visits = entity_tree.visits
        collection_visites = create_monitoring_collection(
            protocol_config, entities=visits, scope=Scope.VISIT
        )
        collection_durations_1 = collection_visites.duration_1
        collection_durations_2 = collection_visites.duration_2

        collection_quotients = gn_divide(collection_durations_1, collection_durations_2)

        assert len(collection_quotients.values) == 3
        assert [v.value for v in collection_quotients.values] == [
            Decimal(15) / Decimal(45),
            Decimal(20) / Decimal(45),
            Decimal(10) / Decimal(35),
        ]
        prop_value_1 = get_value_by_entity_id(collection_quotients, entity_id=1)
        assert prop_value_1.value == Decimal(15) / Decimal(45)
        prop_value_2 = get_value_by_entity_id(collection_quotients, entity_id=2)
        assert prop_value_2.value == Decimal(20) / Decimal(45)
        prop_value_3 = get_value_by_entity_id(collection_quotients, entity_id=3)
        assert prop_value_3.value == Decimal(10) / Decimal(35)

    def test_both_collections_should_hold_same_entities_error(self):
        entity_tree = EntityTree(
            group={"id_sites_group": 1},
            sites=[
                {"id_base_site": 1, "id_sites_group": 1},
                {"id_base_site": 2, "id_sites_group": 1},
                {"id_base_site": 3, "id_sites_group": 1},
            ],
            visits=[],
            observations=[],
        )
        [site_1, site_2, site_3] = entity_tree.sites
        average_value_sites_2023 = PropertyCollection(
            [
                PropertyValue(value=10, entity=site_1),
                PropertyValue(value=20, entity=site_2),
            ]
        )
        average_value_sites_2024 = PropertyCollection(
            [
                PropertyValue(value=11, entity=site_1),
                PropertyValue(value=22, entity=site_2),
                PropertyValue(value=33, entity=site_3),
            ]
        )

        with pytest.raises(IndicatorFrameworkError, match="should hold the same entities"):
            gn_divide(average_value_sites_2023, average_value_sites_2024)

    def test_both_collections_should_have_same_scope_error(self):
        entity_tree = _get_test_entities()
        sites_property = PropertyCollection([PropertyValue(value=10, entity=entity_tree.sites[0])])
        visits_property = PropertyCollection(
            [PropertyValue(value=10, entity=visit) for visit in entity_tree.visits]
        )
        with pytest.raises(IndicatorFrameworkError, match="should have the same scope"):
            gn_divide(sites_property, visits_property)

    def test_it_handles_entities_in_different_orders(self):
        entity_tree = _get_test_entities()
        visits = entity_tree.visits

        visit_durations_1 = PropertyCollection(
            [
                PropertyValue(value=10, entity=visits[0]),
                PropertyValue(value=30, entity=visits[2]),
                PropertyValue(value=20, entity=visits[1]),
            ]
        )
        visit_durations_2 = PropertyCollection(
            [
                PropertyValue(value=3, entity=visits[2]),
                PropertyValue(value=5, entity=visits[1]),
                PropertyValue(value=2, entity=visits[0]),
            ]
        )

        visit_quotients = gn_divide(visit_durations_1, visit_durations_2)

        assert len(visit_quotients.values) == 3
        prop_value_1 = get_value_by_entity_id(visit_quotients, entity_id=1)
        assert prop_value_1.value == 5
        prop_value_2 = get_value_by_entity_id(visit_quotients, entity_id=2)
        assert prop_value_2.value == 4
        prop_value_3 = get_value_by_entity_id(visit_quotients, entity_id=3)
        assert prop_value_3.value == 10

    def test_it_handles_missing_values(self):
        entity_tree = _get_test_entities()
        visits = entity_tree.visits
        visit_durations_1 = PropertyCollection(
            [
                PropertyValue(value=10, entity=visits[0]),
                PropertyValue(value=20, entity=visits[1]),
                PropertyValue(value=None, entity=visits[2]),
            ]
        )
        visit_durations_2 = PropertyCollection(
            [
                PropertyValue(value=1, entity=visits[0]),
                PropertyValue(value=None, entity=visits[1]),
                PropertyValue(value=3, entity=visits[2]),
            ]
        )

        visit_quotients = gn_divide(visit_durations_1, visit_durations_2)

        assert len(visit_quotients.values) == 3
        prop_value_1 = get_value_by_entity_id(visit_quotients, entity_id=1)
        assert prop_value_1.value == 10
        prop_value_2 = get_value_by_entity_id(visit_quotients, entity_id=2)
        assert prop_value_2.value is None
        prop_value_3 = get_value_by_entity_id(visit_quotients, entity_id=3)
        assert prop_value_3.value is None

    def test_it_handles_floats_and_numbers_as_strings(self):
        entity_tree = _get_test_entities()
        visits = entity_tree.visits
        visit_durations_1 = PropertyCollection(
            [
                PropertyValue(value="10.5", entity=visits[0]),
                PropertyValue(value=10.5, entity=visits[1]),
                PropertyValue(value=10.5, entity=visits[2]),
            ]
        )
        visit_durations_2 = PropertyCollection(
            [
                PropertyValue(value=2.1, entity=visits[0]),
                PropertyValue(value="2.1", entity=visits[1]),
                PropertyValue(value=2.1, entity=visits[2]),
            ]
        )

        visit_quotients = gn_divide(visit_durations_1, visit_durations_2)

        assert len(visit_quotients.values) == 3
        for prop_value in visit_quotients.values:
            assert prop_value.value == Decimal("5")

    def test_value_should_be_number_error(self):
        entity_tree = _get_test_entities()
        visits = entity_tree.visits
        visit_durations_1 = PropertyCollection(
            [
                PropertyValue(value="foo", entity=visits[0]),
            ]
        )
        visit_durations_2 = PropertyCollection(
            [
                PropertyValue(value=10, entity=visits[0]),
            ]
        )
        with pytest.raises(IndicatorFrameworkError, match="must be numbers"):
            gn_divide(visit_durations_1, visit_durations_2)

        visit_durations_3 = PropertyCollection(
            [
                PropertyValue(value=10, entity=visits[0]),
            ]
        )
        visit_durations_4 = PropertyCollection(
            [
                PropertyValue(value="bar", entity=visits[0]),
            ]
        )
        with pytest.raises(IndicatorFrameworkError, match="must be numbers"):
            gn_divide(visit_durations_3, visit_durations_4)

    def test_division_by_zero_error(self):
        entity_tree = _get_test_entities()
        visits = entity_tree.visits
        visit_durations_1 = PropertyCollection([PropertyValue(value=10, entity=visits[0])])
        for zero in [0, 0.0, "0"]:
            visit_durations_2 = PropertyCollection([PropertyValue(value=zero, entity=visits[0])])
            with pytest.raises(IndicatorFrameworkError, match="division by zero"):
                gn_divide(visit_durations_1, visit_durations_2)


def full_protocol_config():
    return ProtocolConfig(
        sites_group=[],
        site=["surface", "category"],
        visit=["duration", "nb_of_observers"],
        observation=["size", "age_category"],
    )


def full_entity_tree():
    def site_dict(id_base_site, id_sites_group, specifics):
        return {
            "id_base_site": id_base_site,
            "id_sites_group": id_sites_group,
            "specifics": specifics,
        }

    def visit_dict(id_base_visit, id_base_site, specifics):
        return {
            "id_base_visit": id_base_visit,
            "id_base_site": id_base_site,
            "visit_date_min": date(2023, 6, 1),
            "specifics": specifics,
        }

    def observation_dict(id_observation, id_base_visit, specifics):
        return {
            "id_observation": id_observation,
            "id_base_visit": id_base_visit,
            "cd_nom": 259,
            "specifics": specifics,
        }

    return EntityTree(
        group={"id_sites_group": 1},
        sites=[
            site_dict(1, 1, {"surface": "3000", "category": "1"}),
            site_dict(2, 1, {"surface": "2500", "category": "2"}),
            site_dict(3, 1, {"surface": "8000", "category": "3"}),
        ],
        visits=[
            visit_dict(1, 1, {"duration": "40", "nb_of_observers": "1"}),
            visit_dict(2, 1, {"duration": "45", "nb_of_observers": "2"}),
            visit_dict(3, 2, {"duration": "90", "nb_of_observers": "5"}),
            visit_dict(4, 3, {"duration": "30", "nb_of_observers": "3"}),
            visit_dict(5, 3, {"duration": "25", "nb_of_observers": "2"}),
        ],
        observations=[
            observation_dict(1, 1, {"size": "125", "age_category": "1"}),
            observation_dict(2, 1, {"size": "107", "age_category": "3"}),
            observation_dict(3, 2, {"size": "137", "age_category": "1"}),
            observation_dict(4, 2, {"size": "156", "age_category": "1"}),
            observation_dict(5, 2, {"size": "94", "age_category": "3"}),
            observation_dict(6, 3, {"size": "132", "age_category": "1"}),
            observation_dict(7, 4, {"size": "111", "age_category": "2"}),
            observation_dict(8, 4, {"size": "101", "age_category": "2"}),
            observation_dict(9, 4, {"size": "97", "age_category": "3"}),
            observation_dict(10, 5, {"size": "164", "age_category": "1"}),
        ],
    )


class TestGnMean:
    def test_mean_of_observation_values_with_visit_scope(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        observations = create_monitoring_collection(
            protocol_config, tree.observations, Scope.OBSERVATION
        )

        size_means = gn_mean(observations.size, Scope.VISIT)

        assert size_means.scope == Scope.VISIT
        size_means_by_visit = {prop.entity.id: prop.value for prop in size_means.values}
        assert size_means_by_visit[1] == Decimal("116")
        assert size_means_by_visit[2] == Decimal("129")
        assert size_means_by_visit[3] == Decimal("132")
        assert size_means_by_visit[4] == Decimal("103")
        assert size_means_by_visit[5] == Decimal("164")

    def test_mean_of_observation_values_with_site_scope(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        observations = create_monitoring_collection(
            protocol_config, tree.observations, Scope.OBSERVATION
        )

        size_means = gn_mean(observations.size, Scope.SITE)

        assert size_means.scope == Scope.SITE
        size_means_by_site = {prop.entity.id: prop.value for prop in size_means.values}
        assert size_means_by_site[1] == Decimal("123.8")
        assert size_means_by_site[2] == Decimal("132")
        assert size_means_by_site[3] == Decimal("118.25")

    def test_mean_of_observation_values_with_group_scope(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        observations = create_monitoring_collection(
            protocol_config, tree.observations, Scope.OBSERVATION
        )

        size_means = gn_mean(observations.size, Scope.GROUP)

        assert size_means.scope == Scope.GROUP
        group_size_mean = size_means.values[0].value
        assert group_size_mean == Decimal("122.4")

    def test_mean_of_visit_values_with_site_scope(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        visits = create_monitoring_collection(protocol_config, tree.visits, Scope.VISIT)

        duration_means = gn_mean(visits.duration, Scope.SITE)

        assert duration_means.scope == Scope.SITE
        duration_means_by_site = {prop.entity.id: prop.value for prop in duration_means.values}
        assert duration_means_by_site[1] == Decimal("42.5")
        assert duration_means_by_site[2] == Decimal("90")
        assert duration_means_by_site[3] == Decimal("27.5")

    def test_mean_of_visit_values_with_group_scope(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        visits = create_monitoring_collection(protocol_config, tree.visits, Scope.VISIT)

        duration_means = gn_mean(visits.duration, Scope.GROUP)

        assert duration_means.scope == Scope.GROUP
        group_duration_mean = duration_means.values[0].value
        assert group_duration_mean == Decimal("46")

    def test_mean_of_site_values_with_group_scope(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        sites = create_monitoring_collection(protocol_config, tree.sites, Scope.SITE)

        surface_means = gn_mean(sites.surface, Scope.GROUP)

        assert surface_means.scope == Scope.GROUP
        group_surface_mean = surface_means.values[0].value
        assert group_surface_mean == Decimal("4500")

    def test_weighted_mean_of_observation_values_with_visit_scope(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        observations = create_monitoring_collection(
            protocol_config, tree.observations, Scope.OBSERVATION
        )

        size_means = gn_mean(observations.size, Scope.VISIT, weights=observations.age_category)

        assert size_means.scope == Scope.VISIT
        size_means_by_visit = {prop.entity.id: prop.value for prop in size_means.values}
        assert size_means_by_visit[1] == Decimal("111.5")
        assert size_means_by_visit[2] == Decimal("115")
        assert size_means_by_visit[3] == Decimal("132")
        assert size_means_by_visit[4] == Decimal("102.1428571428571428571428571")
        assert size_means_by_visit[5] == Decimal("164")

    def test_weighted_mean_of_observation_values_with_site_scope(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        observations = create_monitoring_collection(
            protocol_config, tree.observations, Scope.OBSERVATION
        )

        size_means = gn_mean(observations.size, Scope.SITE, weights=observations.age_category)

        assert size_means.scope == Scope.SITE
        size_means_by_site = {prop.entity.id: prop.value for prop in size_means.values}
        assert size_means_by_site[1] == Decimal("113.4444444444444444444444444")
        assert size_means_by_site[2] == Decimal("132")
        assert size_means_by_site[3] == Decimal("109.875")

    def test_weighted_mean_of_observation_values_with_group_scope(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        observations = create_monitoring_collection(
            protocol_config, tree.observations, Scope.OBSERVATION
        )

        size_means = gn_mean(observations.size, Scope.GROUP, weights=observations.age_category)

        assert size_means.scope == Scope.GROUP
        group_size_mean = size_means.values[0].value
        assert group_size_mean == Decimal("112.8888888888888888888888889")

    def test_weighted_mean_of_visit_values_with_site_scope(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        visits = create_monitoring_collection(protocol_config, tree.visits, Scope.VISIT)

        duration_means = gn_mean(visits.duration, Scope.SITE, weights=visits.nb_of_observers)

        assert duration_means.scope == Scope.SITE
        duration_means_by_site = {prop.entity.id: prop.value for prop in duration_means.values}
        assert duration_means_by_site[1] == Decimal("43.33333333333333333333333333")
        assert duration_means_by_site[2] == Decimal("90")
        assert duration_means_by_site[3] == Decimal("28")

    def test_weighted_mean_of_visit_values_with_group_scope(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        visits = create_monitoring_collection(protocol_config, tree.visits, Scope.VISIT)

        duration_means = gn_mean(visits.duration, Scope.GROUP, weights=visits.nb_of_observers)

        assert duration_means.scope == Scope.GROUP
        group_duration_mean = duration_means.values[0].value
        assert group_duration_mean == Decimal("55.38461538461538461538461538")

    def test_weighted_mean_of_site_values_with_group_scope(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        sites = create_monitoring_collection(protocol_config, tree.sites, Scope.SITE)

        surface_means = gn_mean(sites.surface, Scope.GROUP, weights=sites.category)

        assert surface_means.scope == Scope.GROUP
        group_surface_mean = surface_means.values[0].value
        assert group_surface_mean == Decimal("5333.333333333333333333333333")

    def test_target_scope_must_be_greater_error(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        sites = create_monitoring_collection(protocol_config, tree.sites, Scope.SITE)

        with pytest.raises(
            IndicatorFrameworkError,
            match="target scope must be greater than the PropertyCollection scope",
        ):
            gn_mean(sites.surface, Scope.VISIT)

    def test_target_scope_must_be_strictly_greater_error(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        observations = create_monitoring_collection(
            protocol_config, tree.observations, Scope.OBSERVATION
        )

        with pytest.raises(
            IndicatorFrameworkError,
            match="target scope must be greater than the PropertyCollection scope",
        ):
            gn_mean(observations.size, Scope.OBSERVATION)

    def test_property_and_weights_scopes_must_match_error(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        visits = create_monitoring_collection(protocol_config, tree.visits, Scope.VISIT)
        observations = create_monitoring_collection(
            protocol_config, tree.observations, Scope.OBSERVATION
        )
        with pytest.raises(
            IndicatorFrameworkError, match="property and weights must have the same scope"
        ):
            gn_mean(observations.size, Scope.VISIT, visits.nb_of_observers)

    def test_missing_property_value_are_ignored(self):
        protocol_config = ProtocolConfig(
            sites_group=[],
            site=["surface"],
            visit=[],
            observation=[],
        )
        tree = EntityTree(
            group={"id_sites_group": 1},
            sites=[
                {"id_base_site": 1, "id_sites_group": 1, "specifics": {"surface": "100"}},
                {"id_base_site": 2, "id_sites_group": 1, "specifics": {"surface": None}},
                {"id_base_site": 3, "id_sites_group": 1, "specifics": {"surface": "200"}},
            ],
            visits=[],
            observations=[],
        )

        sites = create_monitoring_collection(protocol_config, tree.sites, Scope.SITE)

        surface_means = gn_mean(sites.surface, Scope.GROUP)
        group_surface_mean = surface_means.values[0].value
        assert group_surface_mean == Decimal("150")

    def test_values_with_missing_weight_are_ignored(self):
        protocol_config = ProtocolConfig(
            sites_group=[],
            site=["surface", "category"],
            visit=[],
            observation=[],
        )
        tree = EntityTree(
            group={"id_sites_group": 1},
            sites=[
                {
                    "id_base_site": 1,
                    "id_sites_group": 1,
                    "specifics": {"surface": "100", "category": "1"},
                },
                {
                    "id_base_site": 2,
                    "id_sites_group": 1,
                    "specifics": {"surface": "200", "category": None},
                },
                {
                    "id_base_site": 3,
                    "id_sites_group": 1,
                    "specifics": {"surface": "300", "category": "1"},
                },
                {
                    "id_base_site": 4,
                    "id_sites_group": 1,
                    "specifics": {"surface": "400", "category": None},
                },
            ],
            visits=[],
            observations=[],
        )

        sites = create_monitoring_collection(protocol_config, tree.sites, Scope.SITE)

        surface_means = gn_mean(sites.surface, Scope.GROUP, weights=sites.category)
        global_surface_mean = surface_means.values[0].value
        assert global_surface_mean == Decimal("200")

    def test_possible_input_value_types(self):
        protocol_config = ProtocolConfig(
            sites_group=[],
            site=["surface", "category"],
            visit=[],
            observation=[],
        )
        tree = EntityTree(
            group={"id_sites_group": 1},
            sites=[
                {
                    "id_base_site": 1,
                    "id_sites_group": 1,
                    "specifics": {"surface": "100", "category": 1},
                },
                {
                    "id_base_site": 2,
                    "id_sites_group": 1,
                    "specifics": {"surface": 150.0, "category": "2"},
                },
                {
                    "id_base_site": 3,
                    "id_sites_group": 1,
                    "specifics": {"surface": 75, "category": 3.0},
                },
            ],
            visits=[],
            observations=[],
        )

        sites = create_monitoring_collection(protocol_config, tree.sites, Scope.SITE)

        surface_means = gn_mean(sites.surface, Scope.GROUP, weights=sites.category)
        group_surface_mean = surface_means.values[0].value
        assert group_surface_mean == Decimal("104.1666666666666666666666667")

    def test_property_value_must_be_number_error(self):
        protocol_config = ProtocolConfig(
            sites_group=[],
            site=["surface"],
            visit=[],
            observation=[],
        )
        tree = EntityTree(
            group={"id_sites_group": 1},
            sites=[
                {"id_base_site": 1, "id_sites_group": 1, "specifics": {"surface": "100"}},
                {"id_base_site": 2, "id_sites_group": 1, "specifics": {"surface": "not a number"}},
                {"id_base_site": 3, "id_sites_group": 1, "specifics": {"surface": "100"}},
            ],
            visits=[],
            observations=[],
        )

        sites = create_monitoring_collection(protocol_config, tree.sites, Scope.SITE)

        with pytest.raises(
            IndicatorFrameworkError, match="one or more values of the property are not numbers"
        ):
            gn_mean(sites.surface, Scope.GROUP)

    def test_prop_collection_type_error(self):
        with pytest.raises(
            IndicatorFrameworkError, match="'prop_collection' argument must be a PropertyCollection"
        ):
            gn_mean({"foo": "bar"}, Scope.VISIT)

    def test_weights_argument_type_error(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        observations = create_monitoring_collection(
            protocol_config, tree.observations, Scope.OBSERVATION
        )

        with pytest.raises(
            IndicatorFrameworkError, match="'weights' argument must be a PropertyCollection"
        ):
            gn_mean(observations.size, Scope.VISIT, weights={"foo": "bar"})

    def test_scope_argument_type_error(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        observations = create_monitoring_collection(
            protocol_config, tree.observations, Scope.OBSERVATION
        )

        with pytest.raises(IndicatorFrameworkError, match="'scope' argument must be a Scope"):
            gn_mean(observations.size, "visit")


class TestGnMedian:
    def test_median_of_observation_values_with_visit_scope(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        observations = create_monitoring_collection(
            protocol_config, tree.observations, Scope.OBSERVATION
        )

        medians = gn_median(observations.size, Scope.VISIT)

        assert medians.scope == Scope.VISIT
        medians_by_visit = {prop.entity.id: prop.value for prop in medians.values}
        assert medians_by_visit[1] == Decimal("116")
        assert medians_by_visit[2] == Decimal("137")
        assert medians_by_visit[3] == Decimal("132")
        assert medians_by_visit[4] == Decimal("101")
        assert medians_by_visit[5] == Decimal("164")

    def test_median_of_observation_values_with_site_scope(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        observations = create_monitoring_collection(
            protocol_config, tree.observations, Scope.OBSERVATION
        )

        medians = gn_median(observations.size, Scope.SITE)

        assert medians.scope == Scope.SITE
        medians_by_site = {prop.entity.id: prop.value for prop in medians.values}
        assert medians_by_site[1] == Decimal("125")
        assert medians_by_site[2] == Decimal("132")
        assert medians_by_site[3] == Decimal("106")

    def test_median_of_observation_values_with_group_scope(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        observations = create_monitoring_collection(
            protocol_config, tree.observations, Scope.OBSERVATION
        )

        medians = gn_median(observations.size, Scope.GROUP)

        assert medians.scope == Scope.GROUP
        assert medians.values[0].entity is tree.group
        assert medians.values[0].value == Decimal("118")

    def test_median_of_visit_values_with_site_scope(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        visits = create_monitoring_collection(protocol_config, tree.visits, Scope.VISIT)

        medians = gn_median(visits.duration, Scope.SITE)

        assert medians.scope == Scope.SITE
        medians_by_site = {prop.entity.id: prop.value for prop in medians.values}
        assert medians_by_site[1] == Decimal("42.5")
        assert medians_by_site[2] == Decimal("90")
        assert medians_by_site[3] == Decimal("27.5")

    def test_median_of_visit_values_with_group_scope(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        visits = create_monitoring_collection(protocol_config, tree.visits, Scope.VISIT)

        medians = gn_median(visits.duration, Scope.GROUP)

        assert medians.scope == Scope.GROUP
        assert medians.values[0].entity is tree.group
        assert medians.values[0].value == Decimal("40")

    def test_median_of_site_values_with_group_scope(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        sites = create_monitoring_collection(protocol_config, tree.sites, Scope.SITE)

        medians = gn_median(sites.surface, Scope.GROUP)

        assert medians.scope == Scope.GROUP
        assert medians.values[0].entity is tree.group
        assert medians.values[0].value == Decimal("3000")

    def test_missing_property_value_are_ignored(self):
        protocol_config = ProtocolConfig(sites_group=[], site=["surface"], visit=[], observation=[])
        tree = EntityTree(
            group={"id_sites_group": 1},
            sites=[
                {"id_base_site": 1, "id_sites_group": 1, "specifics": {"surface": "100"}},
                {"id_base_site": 2, "id_sites_group": 1, "specifics": {"surface": None}},
                {"id_base_site": 3, "id_sites_group": 1, "specifics": {"surface": "200"}},
            ],
            visits=[],
            observations=[],
        )
        sites = create_monitoring_collection(protocol_config, tree.sites, Scope.SITE)

        medians = gn_median(sites.surface, Scope.GROUP)

        assert medians.values[0].value == Decimal("150")

    def test_possible_input_value_types(self):
        protocol_config = ProtocolConfig(sites_group=[], site=["surface"], visit=[], observation=[])
        tree = EntityTree(
            group={"id_sites_group": 1},
            sites=[
                {"id_base_site": 1, "id_sites_group": 1, "specifics": {"surface": "100"}},
                {"id_base_site": 2, "id_sites_group": 1, "specifics": {"surface": 150.0}},
                {"id_base_site": 3, "id_sites_group": 1, "specifics": {"surface": 75}},
            ],
            visits=[],
            observations=[],
        )
        sites = create_monitoring_collection(protocol_config, tree.sites, Scope.SITE)

        medians = gn_median(sites.surface, Scope.GROUP)

        assert medians.values[0].value == Decimal("100")

    def test_target_scope_must_be_greater_error(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        sites = create_monitoring_collection(protocol_config, tree.sites, Scope.SITE)

        with pytest.raises(
            IndicatorFrameworkError,
            match="target scope must be greater than the PropertyCollection scope",
        ):
            gn_median(sites.surface, Scope.VISIT)

    def test_target_scope_must_be_strictly_greater_error(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        observations = create_monitoring_collection(
            protocol_config, tree.observations, Scope.OBSERVATION
        )

        with pytest.raises(
            IndicatorFrameworkError,
            match="target scope must be greater than the PropertyCollection scope",
        ):
            gn_median(observations.size, Scope.OBSERVATION)

    def test_property_value_must_be_number_error(self):
        protocol_config = ProtocolConfig(sites_group=[], site=["surface"], visit=[], observation=[])
        tree = EntityTree(
            group={"id_sites_group": 1},
            sites=[
                {"id_base_site": 1, "id_sites_group": 1, "specifics": {"surface": "100"}},
                {"id_base_site": 2, "id_sites_group": 1, "specifics": {"surface": "not a number"}},
                {"id_base_site": 3, "id_sites_group": 1, "specifics": {"surface": "100"}},
            ],
            visits=[],
            observations=[],
        )
        sites = create_monitoring_collection(protocol_config, tree.sites, Scope.SITE)

        with pytest.raises(
            IndicatorFrameworkError, match="one or more values of the property are not numbers"
        ):
            gn_median(sites.surface, Scope.GROUP)

    def test_prop_collection_type_error(self):
        with pytest.raises(
            IndicatorFrameworkError, match="'prop_collection' argument must be a PropertyCollection"
        ):
            gn_median({"foo": "bar"}, Scope.VISIT)

    def test_scope_argument_type_error(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        observations = create_monitoring_collection(
            protocol_config, tree.observations, Scope.OBSERVATION
        )

        with pytest.raises(IndicatorFrameworkError, match="'scope' argument must be a Scope"):
            gn_median(observations.size, "visit")


class TestGnSum:
    def test_sum_of_observation_values_with_visit_scope(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        observations = create_monitoring_collection(
            protocol_config, tree.observations, Scope.OBSERVATION
        )

        sums = gn_sum(observations.size, Scope.VISIT)

        assert sums.scope == Scope.VISIT
        sums_by_visit = {prop.entity.id: prop.value for prop in sums.values}
        assert sums_by_visit[1] == Decimal("232")
        assert sums_by_visit[2] == Decimal("387")
        assert sums_by_visit[3] == Decimal("132")
        assert sums_by_visit[4] == Decimal("309")
        assert sums_by_visit[5] == Decimal("164")

    def test_sum_of_observation_values_with_site_scope(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        observations = create_monitoring_collection(
            protocol_config, tree.observations, Scope.OBSERVATION
        )

        sums = gn_sum(observations.size, Scope.SITE)

        assert sums.scope == Scope.SITE
        sums_by_site = {prop.entity.id: prop.value for prop in sums.values}
        assert sums_by_site[1] == Decimal("619")
        assert sums_by_site[2] == Decimal("132")
        assert sums_by_site[3] == Decimal("473")

    def test_sum_of_observation_values_with_group_scope(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        observations = create_monitoring_collection(
            protocol_config, tree.observations, Scope.OBSERVATION
        )

        sums = gn_sum(observations.size, Scope.GROUP)

        assert sums.scope == Scope.GROUP
        assert sums.values[0].entity is tree.group
        assert sums.values[0].value == Decimal("1224")

    def test_sum_of_visit_values_with_site_scope(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        visits = create_monitoring_collection(protocol_config, tree.visits, Scope.VISIT)

        sums = gn_sum(visits.duration, Scope.SITE)

        assert sums.scope == Scope.SITE
        sums_by_site = {prop.entity.id: prop.value for prop in sums.values}
        assert sums_by_site[1] == Decimal("85")
        assert sums_by_site[2] == Decimal("90")
        assert sums_by_site[3] == Decimal("55")

    def test_sum_of_visit_values_with_group_scope(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        visits = create_monitoring_collection(protocol_config, tree.visits, Scope.VISIT)

        sums = gn_sum(visits.duration, Scope.GROUP)

        assert sums.scope == Scope.GROUP
        assert sums.values[0].entity is tree.group
        assert sums.values[0].value == Decimal("230")

    def test_sum_of_site_values_with_group_scope(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        sites = create_monitoring_collection(protocol_config, tree.sites, Scope.SITE)

        sums = gn_sum(sites.surface, Scope.GROUP)

        assert sums.scope == Scope.GROUP
        assert sums.values[0].entity is tree.group
        assert sums.values[0].value == Decimal("13500")

    def test_missing_property_value_are_ignored(self):
        protocol_config = ProtocolConfig(sites_group=[], site=["surface"], visit=[], observation=[])
        tree = EntityTree(
            group={"id_sites_group": 1},
            sites=[
                {"id_base_site": 1, "id_sites_group": 1, "specifics": {"surface": "100"}},
                {"id_base_site": 2, "id_sites_group": 1, "specifics": {"surface": None}},
                {"id_base_site": 3, "id_sites_group": 1, "specifics": {"surface": "200"}},
            ],
            visits=[],
            observations=[],
        )
        sites = create_monitoring_collection(protocol_config, tree.sites, Scope.SITE)

        sums = gn_sum(sites.surface, Scope.GROUP)

        assert sums.values[0].value == Decimal("300")

    def test_possible_input_value_types(self):
        protocol_config = ProtocolConfig(sites_group=[], site=["surface"], visit=[], observation=[])
        tree = EntityTree(
            group={"id_sites_group": 1},
            sites=[
                {"id_base_site": 1, "id_sites_group": 1, "specifics": {"surface": "100"}},
                {"id_base_site": 2, "id_sites_group": 1, "specifics": {"surface": 150.0}},
                {"id_base_site": 3, "id_sites_group": 1, "specifics": {"surface": 75}},
            ],
            visits=[],
            observations=[],
        )
        sites = create_monitoring_collection(protocol_config, tree.sites, Scope.SITE)

        sums = gn_sum(sites.surface, Scope.GROUP)

        assert sums.values[0].value == Decimal("325")

    def test_target_scope_must_be_greater_error(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        sites = create_monitoring_collection(protocol_config, tree.sites, Scope.SITE)

        with pytest.raises(
            IndicatorFrameworkError,
            match="target scope must be greater than the PropertyCollection scope",
        ):
            gn_sum(sites.surface, Scope.VISIT)

    def test_target_scope_must_be_strictly_greater_error(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        observations = create_monitoring_collection(
            protocol_config, tree.observations, Scope.OBSERVATION
        )

        with pytest.raises(
            IndicatorFrameworkError,
            match="target scope must be greater than the PropertyCollection scope",
        ):
            gn_sum(observations.size, Scope.OBSERVATION)

    def test_property_value_must_be_number_error(self):
        protocol_config = ProtocolConfig(sites_group=[], site=["surface"], visit=[], observation=[])
        tree = EntityTree(
            group={"id_sites_group": 1},
            sites=[
                {"id_base_site": 1, "id_sites_group": 1, "specifics": {"surface": "100"}},
                {"id_base_site": 2, "id_sites_group": 1, "specifics": {"surface": "not a number"}},
                {"id_base_site": 3, "id_sites_group": 1, "specifics": {"surface": "100"}},
            ],
            visits=[],
            observations=[],
        )
        sites = create_monitoring_collection(protocol_config, tree.sites, Scope.SITE)

        with pytest.raises(
            IndicatorFrameworkError, match="one or more values of the property are not numbers"
        ):
            gn_sum(sites.surface, Scope.GROUP)

    def test_prop_collection_type_error(self):
        with pytest.raises(
            IndicatorFrameworkError, match="'prop_collection' argument must be a PropertyCollection"
        ):
            gn_sum({"foo": "bar"}, Scope.VISIT)

    def test_scope_argument_type_error(self):
        protocol_config = full_protocol_config()
        tree = full_entity_tree()
        observations = create_monitoring_collection(
            protocol_config, tree.observations, Scope.OBSERVATION
        )

        with pytest.raises(IndicatorFrameworkError, match="'scope' argument must be a Scope"):
            gn_sum(observations.size, "visit")
