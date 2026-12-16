from datetime import date

from calculatrice_monitoring.eval import (
    EntityTree,
    ProtocolConfig,
    Scope,
    create_monitoring_collection,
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
