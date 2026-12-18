import csv
import dataclasses
import decimal
import statistics
from collections import defaultdict
from datetime import date
from decimal import Decimal
from enum import Enum
from functools import total_ordering
from io import StringIO
from typing import Any, Optional, TypeAlias

from calculatrice_monitoring.models import (
    ReferenceTable,
)


@total_ordering
class Scope(Enum):
    OBSERVATION = 0
    VISIT = 1
    SITE = 2
    GROUP = 3

    def __lt__(self, other):
        if self.__class__ is other.__class__:
            return self.value < other.value
        return NotImplemented


ProtocolSpecificProperties: TypeAlias = list[str]


@dataclasses.dataclass
class ProtocolConfig:
    sites_group: ProtocolSpecificProperties
    site: ProtocolSpecificProperties
    visit: ProtocolSpecificProperties
    observation: ProtocolSpecificProperties


class Entity:
    pass


class Group(Entity):
    id: Any
    id_sites_group: int
    sites_group_name: Optional[str]

    def __init__(
        self,
        manager: "EntityTree",
        id_sites_group: int,
        sites_group_name: Optional[str] = None,
        specifics: Optional[dict] = None,
    ):
        self._manager = manager
        self.id = id_sites_group
        self.id_sites_group = id_sites_group
        self.sites_group_name = sites_group_name
        if specifics:
            for prop_key, prop_value in specifics.items():
                setattr(self, prop_key, prop_value)


class Site(Entity):
    __scope__ = Scope.SITE

    id: Any
    id_base_site: int
    id_sites_group: int
    base_site_name: Optional[str]
    group: Optional[Group]

    def __init__(
        self,
        manager: "EntityTree",
        id_base_site: int,
        id_sites_group: int,
        base_site_name: Optional[str] = None,
        specifics: Optional[dict] = None,
    ):
        self._manager = manager
        self.id = id_base_site
        self.id_base_site = id_base_site
        self.base_site_name = base_site_name
        self.id_sites_group = id_sites_group
        if specifics:
            for prop_key, prop_value in specifics.items():
                setattr(self, prop_key, prop_value)

    @property
    def group(self):
        return self._manager.get_group(self.id_sites_group)


class Visit(Entity):
    __scope__ = Scope.VISIT

    id: Any
    id_base_visit: int
    id_base_site: int
    visit_date_min: date

    def __init__(
        self,
        manager: "EntityTree",
        id_base_visit: int,
        visit_date_min: date,
        id_base_site: int,
        specifics: Optional[dict] = None,
    ):
        self._manager = manager
        self.id = id_base_visit
        self.id_base_visit = id_base_visit
        self.visit_date_min = visit_date_min
        self.id_base_site = id_base_site
        if specifics:
            for prop_key, prop_value in specifics.items():
                setattr(self, prop_key, prop_value)

    @property
    def group(self):
        return self.site.group

    @property
    def site(self):
        return self._manager.get_site(self.id_base_site)


class Observation(Entity):
    id: Any
    visit: Entity
    site: Entity
    cd_nom: int
    id_base_visit: int

    def __init__(
        self,
        manager: "EntityTree",
        id_observation: int,
        cd_nom: int,
        id_base_visit: int,
        specifics: Optional[dict] = None,
    ):
        self._manager = manager
        self.id = id_observation
        self.id_observation = id_observation
        self.cd_nom = cd_nom
        self.id_base_visit = id_base_visit
        if specifics:
            for prop_key, prop_value in specifics.items():
                setattr(self, prop_key, prop_value)

    @property
    def group(self):
        return self.site.group

    @property
    def site(self):
        return self.visit.site

    @property
    def visit(self):
        return self._manager.get_visit(self.id_base_visit)


class EntityTree:
    """Manager class to support links between entities."""

    def __init__(
        self,
        group: dict,
        sites: list[dict],
        visits: list[dict],
        observations: list[dict],
    ):
        self.group = Group(manager=self, **group)
        self._groups_by_id = {self.group.id: self.group}

        self.sites = []
        self._sites_by_id = {}
        for site_dict in sites:
            site_id = site_dict["id_base_site"]
            if site_id in self._sites_by_id:
                raise IndicatorFrameworkError(
                    f"EntityTree: a Site with ID {site_id} already exists"
                )
            site = Site(manager=self, **site_dict)
            self.sites.append(site)
            self._sites_by_id[site.id] = site

        self.visits = []
        self._visits_by_id = {}
        for visit_dict in visits:
            visit_id = visit_dict["id_base_visit"]
            if visit_id in self._visits_by_id:
                raise IndicatorFrameworkError(
                    f"EntityTree: a Visit with ID {visit_id} already exists"
                )
            visit = Visit(manager=self, **visit_dict)
            self.visits.append(visit)
            self._visits_by_id[visit.id] = visit

        self.observations = []
        self._observations_by_id = {}
        for observation_dict in observations:
            observation_id = observation_dict["id_observation"]
            if observation_id in self._observations_by_id:
                raise IndicatorFrameworkError(
                    f"EntityTree: an Observation with ID {observation_id} already exists"
                )
            observation = Observation(manager=self, **observation_dict)
            self.observations.append(observation)
            self._observations_by_id[observation.id] = observation

    def get_group(self, group_id):
        try:
            group = self._groups_by_id[group_id]
        except KeyError as error:
            raise KeyError(f"Group entity with ID {group_id} does not exist") from error
        return group

    def get_site(self, site_id):
        try:
            site = self._sites_by_id[site_id]
        except KeyError as error:
            raise KeyError(f"Site entity with ID {site_id} does not exist") from error
        return site

    def get_visit(self, visit_id):
        try:
            visit = self._visits_by_id[visit_id]
        except KeyError as error:
            raise KeyError(f"Visit entity with ID {visit_id} does not exist") from error
        return visit

    def get_observation(self, observation_id):
        try:
            observation = self._observations_by_id[observation_id]
        except KeyError as error:
            raise KeyError(f"observation entity with ID {observation_id} does not exist") from error
        return observation


class PropertyValue:
    value: Any
    entity: Entity

    def __init__(self, value, entity):
        self.value = value
        self.entity = entity


class PropertyCollection:
    values: list[PropertyValue]
    scope: Scope

    def __init__(self, values, scope=None):
        self.values = values
        if scope:
            self.scope = scope
        else:
            self.scope = self.values[0].entity.__scope__


class MonitoringCollection:
    """MonitoringCollection instances are the entry points to data for indicator codes. The
    following MonitoringCollections will be available:

    - observations
    - visits (not implemented yet)
    - sites (not implemented yet)
    - (groups)

    A MonitoringCollection instance bears a scope and the corresponding PropertyCollections. For
    instance 'abondance' and 'cd_nom' for the scope "observations".
    """

    scope: Scope

    def __init__(self, scope):
        self.scope = scope
        # property collections are added in create function.

    def __len__(self):
        return len(self.entities)

    def __getattr__(self, item):
        """This method is called under two possibilities:
        1. the property exists under the protocol but has not been initialized
           because there is no data.
        2. the property does not exist under the protocol and the default
           AttributeError must be raised.
        """
        monitoring_collection_name = self.scope.name.lower() + "s"
        if not self.entities:
            raise NoDataError(
                f"Cannot compute the indicator because there are no {monitoring_collection_name} "
                "for the given parameters"
            )
        else:
            raise AttributeError(
                f"'MonitoringCollection' object '{monitoring_collection_name}' has "
                f"no property '{item}'"
            )


def create_monitoring_collection(
    protocol_config: ProtocolConfig, entities: list[Entity], scope: Scope
):
    """Given a list of entities it returns the corresponding MonitoringCollection object."""

    def create_prop_collection_from_entities(instances, scope, propname):
        values = []
        for instance in instances:
            values.append(
                PropertyValue(
                    value=getattr(instance, propname, None),
                    entity=instance,
                )
            )
        return PropertyCollection(values=values, scope=scope)

    def install_properties(collection, scope, entities, property_list):
        for prop_key in property_list:
            prop_collection = create_prop_collection_from_entities(
                instances=entities, scope=scope, propname=prop_key
            )
            setattr(collection, prop_key, prop_collection)

    generic_props = generic_props_by_scope[scope]
    specific_props = getattr(protocol_config, scope.name.lower())
    coll = MonitoringCollection(scope=scope)
    if entities:
        install_properties(
            collection=coll, scope=scope, entities=entities, property_list=generic_props
        )
        install_properties(
            collection=coll, scope=scope, entities=entities, property_list=specific_props
        )
    coll.entities = entities
    return coll


generic_props_by_scope = {
    Scope.OBSERVATION: [
        "cd_nom",
    ],
    Scope.VISIT: [
        "visit_date_min",
    ],
    Scope.SITE: ["base_site_name"],
}


def _build_table(data, origin_field, target_field):
    # TODO : how to check for the columns?
    reader = csv.DictReader(StringIO(data))
    lookup = {}
    for row in reader:
        if not row[origin_field] or not row[target_field]:
            continue
        lookup[row[origin_field]] = row[target_field]
    return lookup


def gn_extract(
    ref_table: ReferenceTable, origin_field: str, target_field: str, properties: PropertyCollection
):
    values = []
    lookup_map = _build_table(ref_table.data, origin_field, target_field)
    for prop in properties.values:
        values.append(
            PropertyValue(
                value=lookup_map.get(str(prop.value)),
                entity=prop.entity,
            )
        )
    return PropertyCollection(values=values, scope=properties.scope)


def fetch_prop_value(prop_collection: PropertyCollection, entity_id: Any) -> Any:
    """Look into the PropertyCollection for the PropertyValue corresponding to the entity ID.

    :return: the value of the PropertyValue if found else None
    """
    for prop_value in prop_collection.values:
        if prop_value.entity.id == entity_id:
            return prop_value.value
    return None


def gn_mean(
    prop_collection: PropertyCollection,
    scope: Optional[Scope] = Scope.GROUP,
    weights: Optional[PropertyCollection] = None,
) -> PropertyCollection:
    """Returns a property collection with mean values of the given property at the given scope.

    If a property collection is provided for the weights the function returns the weighted mean
    values. If the input property has values without their corresponding weight those input values
    are silently discarded.
    """
    if not isinstance(prop_collection, PropertyCollection):
        raise IndicatorFrameworkError(
            "gn_mean: 'prop_collection' argument must be a PropertyCollection"
        )
    if not isinstance(scope, Scope):
        raise IndicatorFrameworkError("gn_mean: 'scope' argument must be a Scope")
    if weights is not None and not isinstance(weights, PropertyCollection):
        raise IndicatorFrameworkError("gn_mean: 'weights' argument must be a PropertyCollection")
    if scope <= prop_collection.scope:
        raise IndicatorFrameworkError(
            "gn_mean: target scope must be greater than the PropertyCollection scope"
        )
    if weights and prop_collection.scope != weights.scope:
        raise IndicatorFrameworkError("gn_mean: property and weights must have the same scope")

    parent_entities = {}
    value_sums_by_parent_entities = defaultdict(lambda: Decimal(0))
    weights_sums_by_parent_entities = defaultdict(lambda: Decimal(0))
    for prop_value in prop_collection.values:
        if prop_value.value is None:
            # If the value is missing it is ignored
            continue
        try:
            decimal_value = Decimal(prop_value.value)
        except decimal.InvalidOperation as error:
            raise IndicatorFrameworkError(
                "gn_mean: one or more values of the property are not numbers"
            ) from error

        if weights:
            weight = fetch_prop_value(weights, prop_value.entity.id)
            if weight is None:
                # If the weight is missing the value is ignored
                continue
            decimal_weight = Decimal(weight)
        else:
            decimal_weight = Decimal("1")

        parent_entity = getattr(prop_value.entity, scope.name.lower())
        if parent_entity.id not in parent_entities:
            parent_entities[parent_entity.id] = parent_entity
        value_sums_by_parent_entities[parent_entity.id] += decimal_value * decimal_weight
        weights_sums_by_parent_entities[parent_entity.id] += decimal_weight
    return PropertyCollection(
        values=[
            PropertyValue(
                value=value_sums_by_parent_entities[scope_entity_id]
                / weights_sums_by_parent_entities[scope_entity_id],
                entity=scope_entity,
            )
            for scope_entity_id, scope_entity in parent_entities.items()
        ],
        scope=scope,
    )


def gn_median(
    prop_collection: PropertyCollection, scope: Optional[Scope] = Scope.GROUP
) -> PropertyCollection:
    """Returns a property collection with median values of the given property at the given scope.

    Missing values are ignored.
    """
    if not isinstance(prop_collection, PropertyCollection):
        raise IndicatorFrameworkError(
            "gn_median: 'prop_collection' argument must be a PropertyCollection"
        )
    if not isinstance(scope, Scope):
        raise IndicatorFrameworkError("gn_median: 'scope' argument must be a Scope")
    if scope <= prop_collection.scope:
        raise IndicatorFrameworkError(
            "gn_median: target scope must be greater than the PropertyCollection scope"
        )

    parent_entities = {}
    values_by_parent_entities = defaultdict(list)
    for prop_value in prop_collection.values:
        if prop_value.value is None:
            # If the value is missing it is ignored
            continue
        try:
            decimal_value = Decimal(prop_value.value)
        except decimal.InvalidOperation as error:
            raise IndicatorFrameworkError(
                "gn_median: one or more values of the property are not numbers"
            ) from error

        parent_entity = getattr(prop_value.entity, scope.name.lower())
        if parent_entity.id not in parent_entities:
            parent_entities[parent_entity.id] = parent_entity
        values_by_parent_entities[parent_entity.id].append(decimal_value)
    return PropertyCollection(
        values=[
            PropertyValue(
                value=statistics.median(values_by_parent_entities[scope_entity_id]),
                entity=scope_entity,
            )
            for scope_entity_id, scope_entity in parent_entities.items()
        ],
        scope=scope,
    )


def gn_sum(
    prop_collection: PropertyCollection, scope: Optional[Scope] = Scope.GROUP
) -> PropertyCollection:
    """Returns a property collection with the sum of the values of the given property at the
    given scope.

    Missing values are ignored.
    """
    if not isinstance(prop_collection, PropertyCollection):
        raise IndicatorFrameworkError(
            "gn_sum: 'prop_collection' argument must be a PropertyCollection"
        )
    if not isinstance(scope, Scope):
        raise IndicatorFrameworkError("gn_sum: 'scope' argument must be a Scope")
    if scope <= prop_collection.scope:
        raise IndicatorFrameworkError(
            "gn_sum: target scope must be greater than the PropertyCollection scope"
        )

    parent_entities = {}
    value_sums_by_parent_entities = defaultdict(lambda: Decimal(0))
    for prop_value in prop_collection.values:
        if prop_value.value is None:
            # If the value is missing it is ignored
            continue
        try:
            decimal_value = Decimal(prop_value.value)
        except decimal.InvalidOperation as error:
            raise IndicatorFrameworkError(
                "gn_sum: one or more values of the property are not numbers"
            ) from error

        parent_entity = getattr(prop_value.entity, scope.name.lower())
        if parent_entity.id not in parent_entities:
            parent_entities[parent_entity.id] = parent_entity
        value_sums_by_parent_entities[parent_entity.id] += decimal_value
    return PropertyCollection(
        values=[
            PropertyValue(
                value=value_sums_by_parent_entities[scope_entity_id],
                entity=scope_entity,
            )
            for scope_entity_id, scope_entity in parent_entities.items()
        ],
        scope=scope,
    )


def _gn_operate(prop_collection_1, prop_collection_2, operation, op_name):
    def convert_to_decimal_number(value):
        try:
            return Decimal(str(value))
        except decimal.InvalidOperation as error:
            raise IndicatorFrameworkError(
                f"{op_name}: values must be numbers or convertible to numbers. {value} received."
            ) from error

    if prop_collection_1.scope != prop_collection_2.scope:
        raise IndicatorFrameworkError(
            f"{op_name}: both property collections should have the same scope"
        )

    entities_set_1 = {value.entity for value in prop_collection_1.values}
    entities_set_2 = {value.entity for value in prop_collection_2.values}
    if entities_set_1 != entities_set_2:
        raise IndicatorFrameworkError(
            f"{op_name}: both property collections should hold the same entities"
        )

    values = []

    for prop_value_1 in prop_collection_1.values:
        for candidate_value in prop_collection_2.values:
            if prop_value_1.entity == candidate_value.entity:
                prop_value_2 = candidate_value
        if prop_value_1.value is None or prop_value_2.value is None:
            new_value = None
        else:
            value1 = convert_to_decimal_number(prop_value_1.value)
            value2 = convert_to_decimal_number(prop_value_2.value)
            new_value = operation(value1, value2)
        values.append(
            PropertyValue(
                value=new_value,
                entity=prop_value_1.entity,
            )
        )
    return PropertyCollection(values=values, scope=prop_collection_1.scope)


def gn_add(prop_collection_1: PropertyCollection, prop_collection_2: PropertyCollection):
    return _gn_operate(prop_collection_1, prop_collection_2, lambda a, b: a + b, "gn_add")


def gn_substract(prop_collection_1: PropertyCollection, prop_collection_2: PropertyCollection):
    return _gn_operate(prop_collection_1, prop_collection_2, lambda a, b: a - b, "gn_substract")


def gn_multiply(prop_collection_1: PropertyCollection, prop_collection_2: PropertyCollection):
    return _gn_operate(prop_collection_1, prop_collection_2, lambda a, b: a * b, "gn_multiply")


def gn_divide(prop_collection_1: PropertyCollection, prop_collection_2: PropertyCollection):
    def divide(a, b):
        if b == Decimal("0"):
            raise IndicatorFrameworkError("gn_divide: division by zero")
        return a / b

    return _gn_operate(prop_collection_1, prop_collection_2, divide, "gn_divide")


class IndicatorError(Exception):
    pass


class IndicatorFrameworkError(Exception):
    pass


class NoDataError(IndicatorError):
    """This exception is raised when the indicator cannot be computed because there is no data
    for the given visualization parameters.
    """

    pass
