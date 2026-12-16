# ruff: noqa: N802  # (N802=Function name should be lowercase)
# ruff: noqa: PLC2401  # (PLC2401=Function name contains a non-ASCII character)
import collections
import csv
import dataclasses
import decimal
import enum
import statistics
import traceback
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from enum import Enum
from io import StringIO
from typing import Any, Optional, TypeAlias

import scipy
from geonature.utils.env import db
from gn_module_monitoring.config.repositories import get_config
from gn_module_monitoring.monitoring.models import (
    TMonitoringModules,
    TMonitoringObservations,
    TMonitoringSites,
    TMonitoringSitesGroups,
    TMonitoringVisits,
)
from marshmallow import ValidationError

from calculatrice_monitoring.models import (
    Indicator,
    ReferenceTable,
    VizBlockConfig,
    VizBlockScope,
    VizBlockType,
)
from calculatrice_monitoring.schemas import HeadersAndRowsSchema, VizDataSchema


class Scope(Enum):
    OBSERVATION = "observation"
    VISIT = "visit"
    SITE = "site"
    GLOBAL = "global"


ProtocolSpecificProperties: TypeAlias = list[str]


@dataclasses.dataclass
class ProtocolConfig:
    sites_group: ProtocolSpecificProperties
    site: ProtocolSpecificProperties
    visit: ProtocolSpecificProperties
    observation: ProtocolSpecificProperties


class Entity:
    pass


class Root(Entity):
    pass


# ROOT is a placeholder value for the entity of PropertyValue at the "global" scope.
ROOT = Root()


def _get_props_from_model_instance(config, model_instance):
    props_dict = {}
    specific_props = config["specific"]
    data = model_instance.data if model_instance.data else {}
    for prop_key, _ in specific_props.items():
        props_dict[prop_key] = data.get(prop_key)
    return props_dict


def get_protocol_config(protocol: TMonitoringModules) -> ProtocolConfig:
    full_config = get_config(protocol.module_code)
    properties = {
        level: list(full_config[level]["specific"].keys())
        for level in ["sites_group", "site", "visit", "observation"]
    }
    return ProtocolConfig(**properties)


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
        specifics: Optional[dict],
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
        specifics: Optional[dict],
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
        self._groups_by_id = {self.group.id, self.group}

        self.sites = []
        self._sites_by_id = {}
        for site_dict in sites:
            site = Site(manager=self, **site_dict)
            self.sites.append(site)
            self._sites_by_id[site.id] = site

        self.visits = []
        self._visits_by_id = {}
        for visit_dict in visits:
            visit = Visit(manager=self, **visit_dict)
            self.visits.append(visit)
            self._visits_by_id[visit.id] = visit

        self.observations = []
        self._observations_by_id = {}
        for observation_dict in observations:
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


def build_entity_tree_from_monitoring_objects(
    protocol: TMonitoringModules,
    group: TMonitoringSitesGroups,
    sites: list[TMonitoringSites],
    visits: list[TMonitoringVisits],
    observations: list[TMonitoringObservations],
) -> EntityTree:
    config = get_config(protocol.module_code)

    def monitoring_object_to_dict(level, obj, fields) -> dict:
        row = {field: getattr(obj, field) for field in fields}
        row["specifics"] = _get_props_from_model_instance(config[level], obj)
        return row

    return EntityTree(
        group=monitoring_object_to_dict(
            "sites_group", group, ["id_sites_group", "sites_group_name"]
        ),
        sites=[
            monitoring_object_to_dict(
                "site", site, ["id_base_site", "id_sites_group", "base_site_name"]
            )
            for site in sites
        ],
        visits=[
            monitoring_object_to_dict(
                "visit", visit, ["id_base_visit", "id_base_site", "visit_date_min"]
            )
            for visit in visits
        ],
        observations=[
            monitoring_object_to_dict(
                "observation", observation, ["id_observation", "id_base_visit", "cd_nom"]
            )
            for observation in observations
        ],
    )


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
        monitoring_collection_name = self.scope.value + "s"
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


generic_props_by_scope = {
    Scope.OBSERVATION: [
        "cd_nom",
    ],
    Scope.VISIT: [
        "visit_date_min",
    ],
    Scope.SITE: ["base_site_name"],
}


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
    specific_props = getattr(protocol_config, scope.value)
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


@dataclass
class Campaign:
    start_date: datetime
    end_date: datetime


class CampaignVars:
    def __init__(self, vars):
        for name, value in vars.items():
            setattr(self, name, value)


class CampaignResult:
    def __init__(self, start_date, end_date, vars):
        self.start_date = start_date
        self.end_date = end_date
        self.vars = CampaignVars(vars)


@dataclass
class VizDataset:
    label: str
    data: list[Decimal]


@dataclass
class VizData:
    datasets: list[VizDataset]
    labels: list[str]


# --- UTILITY FUNCTIONS INJECTED IN EVAL CONTEXT ---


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
    scope: Scope = Scope.GLOBAL,
    weights: PropertyCollection = None,
) -> PropertyCollection:
    """Returns a property collection with mean values of the given property at the given scope.

    If a property collection is provided for the weights the function returns the weighted mean
    values. If the input property has values without their corresponding weight those input values
    are silently discarded.
    """
    if scope == Scope.GLOBAL:
        moyenne = statistics.mean(
            Decimal(prop_value.value) for prop_value in prop_collection.values
        )
        return PropertyCollection(
            values=[PropertyValue(value=moyenne, entity=ROOT)], scope=Scope.GLOBAL
        )
    else:
        sums = defaultdict(lambda: Decimal(0))
        weights_sums = defaultdict(lambda: Decimal(0))
        scope_entities = {}
        for prop_value in prop_collection.values:
            if prop_value.value is None:
                # FIXME: missing value => we should fail properly here
                continue  # for now we just skip it
            scope_entity = getattr(prop_value.entity, scope.value)
            scope_entities[scope_entity.id] = scope_entity
            if weights:
                weight = fetch_prop_value(weights, prop_value.entity.id)
                if weight is None:
                    continue
                dweight = Decimal(weight) / Decimal(100)
                sums[scope_entity.id] += Decimal(prop_value.value) * dweight
                weights_sums[scope_entity.id] += dweight
            else:
                sums[scope_entity.id] += Decimal(prop_value.value)
                weights_sums[scope_entity.id] += Decimal(1)
        return PropertyCollection(
            values=[
                PropertyValue(
                    value=sums[scope_entity_id] / weights_sums[scope_entity_id],
                    entity=scope_entity,
                )
                for scope_entity_id, scope_entity in scope_entities.items()
            ],
            scope=scope,
        )


def gn_median(prop_collection: PropertyCollection) -> PropertyCollection:
    """Returns the median value for the given property collection (for now the only implemented
    scope is "global")."""
    median = statistics.median([Decimal(prop_value.value) for prop_value in prop_collection.values])
    values = [
        PropertyValue(
            value=median,
            entity=ROOT,
        )
    ]
    return PropertyCollection(values=values, scope=Scope.GLOBAL)


def gn_add(prop_collection_1: PropertyCollection, prop_collection_2: PropertyCollection):
    def convert_to_decimal_number(value):
        try:
            return Decimal(str(value))
        except decimal.InvalidOperation as error:
            raise IndicatorFrameworkError(
                f"gn_add: values must be numbers or convertible to numbers. {value1} received."
            ) from error

    if prop_collection_1.scope != prop_collection_2.scope:
        raise IndicatorFrameworkError(
            "gn_add: both property collections should have the same scope"
        )

    entities_set_1 = {value.entity for value in prop_collection_1.values}
    entities_set_2 = {value.entity for value in prop_collection_2.values}
    if entities_set_1 != entities_set_2:
        raise IndicatorFrameworkError(
            "gn_add: both property collections should hold the same entities"
        )

    values = []

    for prop_value_1 in prop_collection_1.values:
        for candidate_value in prop_collection_2.values:
            if prop_value_1.entity == candidate_value.entity:
                prop_value_2 = candidate_value
        if prop_value_1.value is None or prop_value_2.value is None:
            new_value = None
        else:
            value1 = prop_value_1.value
            if type(value1) is not int:
                value1 = convert_to_decimal_number(value1)
            value2 = prop_value_2.value
            if type(value2) is not int:
                value2 = convert_to_decimal_number(value2)
            new_value = value1 + value2
        values.append(
            PropertyValue(
                value=new_value,
                entity=prop_value_1.entity,
            )
        )
    return PropertyCollection(values=values, scope=prop_collection_1.scope)


# --- VISUALIZE FUNCTION AND SUB-FUNCTIONS ---


def create_monitoring_collections(
    protocol: TMonitoringModules,
    observations: list[Observation],
    visits: list[Visit],
    sites: list[Site],
) -> dict[Scope, MonitoringCollection]:
    protocol_config = get_protocol_config(protocol)
    return {
        Scope.OBSERVATION: create_monitoring_collection(
            protocol_config=protocol_config, entities=observations, scope=Scope.OBSERVATION
        ),
        Scope.VISIT: create_monitoring_collection(
            protocol_config=protocol_config, entities=visits, scope=Scope.VISIT
        ),
        Scope.SITE: create_monitoring_collection(
            protocol_config=protocol_config, entities=sites, scope=Scope.SITE
        ),
    }


class IndicatorError(Exception):
    pass


class UnexpectedIndicatorErrorScope(enum.Enum):
    campaign = "campaign"
    overview = "overview"
    statistical_tests = "statistical_tests"


class UnexpectedIndicatorError(Exception):
    def __init__(self, *args, scope: UnexpectedIndicatorErrorScope):
        self.scope = scope
        super().__init__(*args)


class IndicatorFrameworkError(Exception):
    pass


class NoDataError(IndicatorError):
    """This exception is raised when the indicator cannot be computed because there is no data
    for the given visualization parameters.
    """

    pass


class VisualizationConfigError(Exception):
    pass


class VisualizationErrorType(enum.Enum):
    public = "public"
    internal = "internal"


def create_context(
    group: Group,
    collections: dict[Scope, MonitoringCollection],
    reference_tables: list[ReferenceTable],
) -> dict:
    context = {}
    context["gn_mean"] = gn_mean
    # context["create_abondance_perc"] = create_abondance_perc
    context["observations"] = collections[Scope.OBSERVATION]
    context["visites"] = collections[Scope.VISIT]
    context["sites"] = collections[Scope.SITE]
    context["group"] = group
    context["gn_median"] = gn_median
    context["gn_add"] = gn_add
    context["Scope"] = Scope
    context["gn_extract"] = gn_extract
    context["gn_add"] = gn_add
    context["IndicatorError"] = IndicatorError
    for rf in reference_tables:
        context[rf.code] = rf
    return context


def create_overview_context(campaign_results):
    context = {}
    context["campaigns"] = campaign_results
    context["gn_mean"] = gn_mean
    context["gn_median"] = gn_median
    context["Scope"] = Scope
    context["gn_extract"] = gn_extract
    context["IndicatorError"] = IndicatorError
    return context


def create_statistical_tests_context(campaign_results):
    context = {}
    context["campaigns"] = campaign_results
    context["gn_mean"] = gn_mean
    context["gn_median"] = gn_median
    context["Scope"] = Scope
    context["gn_extract"] = gn_extract
    context["IndicatorError"] = IndicatorError
    context["collections"] = collections
    context["scipy"] = scipy
    return context


def evaluate(code, context):
    global_context = context
    local_context = {}
    exec(code, global_context, local_context)
    return local_context


def _truncate(value):
    return value.quantize(Decimal(".00"), rounding=ROUND_HALF_UP)


def format_numbers(data):
    """Recursively round decimal numbers (Decimal and float) to 2 decimal places.

    Dicts, lists and tuples are traversed; integers, strings and any other value are
    returned untouched. The input is never mutated.
    """
    if isinstance(data, dict):
        return {key: format_numbers(value) for key, value in data.items()}
    if isinstance(data, list):
        return [format_numbers(item) for item in data]
    if isinstance(data, tuple):
        return tuple(format_numbers(item) for item in data)
    if isinstance(data, float):
        decimal = Decimal(str(data))
        return _truncate(decimal) if decimal.is_finite() else data
    if isinstance(data, Decimal) and data.is_finite():
        return _truncate(data)
    return data


def convert_datasets_to_table_data(viz_data: VizData):
    headers = [""]
    columns = []
    for ds in viz_data["datasets"]:
        headers.append(ds["label"])
        # columns.append(map(_truncate, ds["data"]))
        columns.append(ds["data"])
    rows = [list(row) for row in zip(viz_data["labels"], *columns)]
    return {
        "headers": headers,
        "rows": rows,
    }


def get_vizblock_variable_value(
    vizblock_config: VizBlockConfig, variables: dict, variable_name: str
):
    try:
        return variables[variable_name]
    except KeyError as error:
        raise VisualizationConfigError(
            f"Configured variable '{variable_name}' "
            f"for visualization block '{vizblock_config.title}' does not exist."
        ) from error


def prepare_table_vizblock_data(vizblock_config: VizBlockConfig, variables: dict):
    varname = vizblock_config.params["variable"]
    raw_data = get_vizblock_variable_value(vizblock_config, variables, varname)
    clean_data = None
    try:
        clean_data = VizDataSchema().load(raw_data)
    except ValidationError:
        pass
    if clean_data:
        return convert_datasets_to_table_data(clean_data)
    try:
        clean_data = HeadersAndRowsSchema().load(raw_data)
    except ValidationError as error:
        raise VisualizationConfigError(
            f"The visualization block '{vizblock_config.title} of type table "
            "received a value which is neither to the format datasets+labels "
            "nor to the format datasets+rows."
        ) from error
    return clean_data


def build_viz_blocks(variables, indicator, scope=VizBlockScope.campaign):
    viz_config = db.session.scalars(
        db.select(VizBlockConfig).filter(
            VizBlockConfig.id_indicator == indicator.id_indicator,
            VizBlockConfig.scope == scope,
        )
    ).all()
    viz_blocks = []
    for viz_conf_item in viz_config:
        vizblock_type = viz_conf_item.type
        data = None
        try:
            if vizblock_type == VizBlockType.scalar:
                varname = viz_conf_item.params["variable"]
                value = get_vizblock_variable_value(viz_conf_item, variables, varname)
                try:
                    data = {"figure": value.values[0].value}
                except AttributeError:
                    data = {"figure": float(value)}
            elif vizblock_type == VizBlockType.bar_chart:
                varname = viz_conf_item.params["variable"]
                raw_data = get_vizblock_variable_value(viz_conf_item, variables, varname)
                data = VizDataSchema().load(raw_data)
            elif vizblock_type == VizBlockType.line_chart:
                varname = viz_conf_item.params["variable"]
                raw_data = get_vizblock_variable_value(viz_conf_item, variables, varname)
                data = VizDataSchema().load(raw_data)
            elif vizblock_type == VizBlockType.table:
                data = prepare_table_vizblock_data(viz_conf_item, variables)
            else:
                raise Exception(f"not implemented viz block type {vizblock_type}")
        except ValidationError as err:
            raise VisualizationConfigError(
                'Il y a une erreur dans le format de la variable du bloc de visualisation "'
                f'{viz_conf_item.title}" de type "{viz_conf_item.type.name}": {err.messages_dict}'
            ) from err
        viz_blocks.append(
            {
                "type": viz_conf_item.type.value,
                "title": viz_conf_item.title,
                "info": viz_conf_item.info,
                "description": viz_conf_item.description,
                "data": format_numbers(data),
            }
        )
    return viz_blocks


def _get_error_line_number(error: Exception) -> int:
    """Return the line number of the last frame of indicator code
    in the given exception's traceback."""
    tb = error.__traceback__
    lineno = tb.tb_lineno
    stack_summary = traceback.extract_tb(tb)
    for frame_summary in stack_summary:
        if frame_summary.filename == "<string>":
            lineno = frame_summary.lineno
    return lineno


def evaluate_campaign(
    indicator: Indicator, monitoring_sites_group: TMonitoringSitesGroups, campaign: Campaign
):
    code = indicator.source_code

    monitoring_sites = db.session.scalars(
        db.select(TMonitoringSites).filter(
            TMonitoringSites.id_sites_group == monitoring_sites_group.id_sites_group
        )
    ).all()

    sites_ids = [site.id_base_site for site in monitoring_sites]

    visits_query = (
        db.select(TMonitoringVisits)
        .filter(TMonitoringVisits.id_base_site.in_(sites_ids))
        .filter(TMonitoringVisits.visit_date_min >= campaign.start_date)
        .filter(TMonitoringVisits.visit_date_min <= campaign.end_date)
    )
    monitoring_visits = db.session.scalars(visits_query).unique().all()

    observations_query = db.select(TMonitoringObservations).filter(
        TMonitoringObservations.id_base_visit.in_(
            [visit.id_base_visit for visit in monitoring_visits]
        )
    )
    monitoring_observations = db.session.scalars(observations_query).all()

    entity_tree = build_entity_tree_from_monitoring_objects(
        indicator.protocol,
        monitoring_sites_group,
        monitoring_sites,
        monitoring_visits,
        monitoring_observations,
    )
    group = entity_tree.group
    sites = entity_tree.sites
    visits = entity_tree.visits
    observations = entity_tree.observations

    collections = create_monitoring_collections(indicator.protocol, observations, visits, sites)
    context = create_context(group, collections, indicator.reference_tables)
    try:
        variables = evaluate(code, context)
    except IndicatorError:
        # Expected error continue
        raise
    except Exception as error:
        raise UnexpectedIndicatorError(scope=UnexpectedIndicatorErrorScope.campaign) from error
    return variables


def visualize_campaign(
    indicator: Indicator, monitoring_sites_group: TMonitoringSitesGroups, campaign: Campaign
):
    variables = evaluate_campaign(indicator, monitoring_sites_group, campaign)
    return build_viz_blocks(variables, indicator)


def visualize_overview(
    indicator: Indicator, monitoring_sites_group: TMonitoringSitesGroups, campaigns: list[Campaign]
):
    campaign_results = []
    for campaign in campaigns:
        campaign_results.append(
            CampaignResult(
                start_date=campaign.start_date,
                end_date=campaign.end_date,
                vars=evaluate_campaign(indicator, monitoring_sites_group, campaign),
            )
        )
    context = create_overview_context(campaign_results)
    try:
        variables = evaluate(indicator.overview_source_code, context)
    except IndicatorError:
        # Expected error continue
        raise
    except Exception as error:
        raise UnexpectedIndicatorError(scope=UnexpectedIndicatorErrorScope.overview) from error
    return build_viz_blocks(variables, indicator, scope=VizBlockScope.overview)


def visualize_statistical_tests(
    indicator: Indicator, monitoring_sites_group: TMonitoringSitesGroups, campaigns: list[Campaign]
):
    campaign_results = []
    for campaign in campaigns:
        campaign_results.append(
            CampaignResult(
                start_date=campaign.start_date,
                end_date=campaign.end_date,
                vars=evaluate_campaign(indicator, monitoring_sites_group, campaign),
            )
        )
    context = create_statistical_tests_context(campaign_results)
    try:
        variables = evaluate(indicator.statistical_tests_source_code, context)
    except IndicatorError:
        # Expected error continue
        raise
    except Exception as error:
        raise UnexpectedIndicatorError(
            scope=UnexpectedIndicatorErrorScope.statistical_tests
        ) from error
    return build_viz_blocks(variables, indicator, scope=VizBlockScope.statistical_tests)


def visualize(
    indicator: Indicator,
    monitoring_sites_group: TMonitoringSitesGroups,
    campaigns: list[Campaign],
    viz_type: str,
):
    try:
        if viz_type == "campaign":
            viz_blocks = visualize_campaign(indicator, monitoring_sites_group, campaigns[0])
        elif viz_type == "overview":
            viz_blocks = visualize_overview(indicator, monitoring_sites_group, campaigns)
        elif viz_type == "statisticalTests":
            viz_blocks = visualize_statistical_tests(indicator, monitoring_sites_group, campaigns)
    except IndicatorError as error:
        return {
            "error": {"type": VisualizationErrorType.public.value, "message": str(error)},
            "vizBlocks": [],
        }
    except UnexpectedIndicatorError as error:
        cause = error.__cause__
        scope = error.scope
        error_type = type(cause).__name__
        error_message = str(cause)
        error_line_number = _get_error_line_number(cause)
        message = f"{error_type}: {error_message} at line {error_line_number} of {scope.name}"
        return {
            "error": {
                "type": VisualizationErrorType.internal.value,
                "message": message,
            },
            "vizBlocks": [],
        }
    except VisualizationConfigError as error:
        return {
            "error": {
                "type": VisualizationErrorType.internal.value,
                "message": str(error),
            },
            "vizBlocks": [],
        }

    return {
        "error": None,
        "vizBlocks": viz_blocks,
    }
