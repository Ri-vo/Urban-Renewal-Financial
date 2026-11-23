"""Dated arithmetic evidence, independent of R2 eligibility and thresholds."""
from dataclasses import asdict, dataclass
from decimal import Decimal, localcontext
from fractions import Fraction
import re


def quantity(value):
    if isinstance(value, str) and re.fullmatch(r'[0-9]{1,24}(?:\.[0-9]{1,16})?', value):
        return Decimal(value)
    return None


@dataclass(frozen=True)
class RatioEvidence:
    site_id: str
    scope: str
    definition: str
    edition: str
    reference_date: str
    source: str
    metric: str
    approved_value: str | None = None
    legal_site_area: str | None = None
    building_footprint: str | None = None
    gross_floor_area: str | None = None
    far_floor_area: str | None = None
    plan_limit: str | None = None
    limit_source: str | None = None
    limit_kind: str | None = None
    limit_edition: str | None = None
    limit_applies_to_edition: str | None = None
    limit_date: str | None = None
    limit_scope: str | None = None
    limit_definition: str | None = None
    # Caller attestations are required for arithmetic comparison, not legal approval.
    source_verified: bool = False
    limit_source_verified: bool = False
    far_category_resolved: bool = False


def _identified(item):
    return (item.metric in ('BCR', 'FAR') and
            all((item.site_id, item.scope, item.definition, item.edition, item.reference_date, item.source)))


def arithmetic(item):
    denominator = quantity(item.legal_site_area)
    numerator = quantity(item.far_floor_area if item.metric == 'FAR' else item.building_footprint)
    published = quantity(item.approved_value)
    result = dict(asdict(item), calculated_percent=None, arithmetic_status='unresolved', reason=None)
    if not _identified(item):
        return dict(result, reason='source_edition_or_scope_unverified')
    if not denominator or not numerator or not published:
        reason = ('far_floor_area_missing' if item.metric == 'FAR' and not numerator
                  else 'published_or_same_scope_area_missing')
        return dict(result, reason=reason)
    exact = Fraction(numerator) * 100 / Fraction(denominator)
    # Round only for comparison with the precision actually printed in the notice.
    places = -published.as_tuple().exponent
    scaled = exact * 10 ** places
    rounded = (2 * scaled.numerator + scaled.denominator) // (2 * scaled.denominator)
    with localcontext() as context:
        context.prec = 50
        calculated = format(Decimal(rounded).scaleb(-places), 'f')
    return dict(result, calculated_percent=calculated, exact_fraction=str(exact),
                arithmetic_status='matches_published' if Decimal(calculated) == published else 'differs_from_published')


def _difference(before, after, reason=None):
    old, new = quantity(before), quantity(after)
    if reason or old is None or new is None:
        return dict(state='non_comparable', reason=reason or 'value_missing', delta=None)
    with localcontext() as context:
        context.prec = 50
        return dict(state='comparable', reason=None, delta=format(new - old, 'f'))


def compare_editions(before, after):
    """Compare published values of the same quantity and scope across dated editions."""
    key = lambda item: (item.site_id, item.scope, item.definition, item.metric)
    if not _identified(before) or not _identified(after):
        reason = 'source_edition_or_scope_unverified'
    elif key(before) != key(after):
        reason = 'incompatible_scope_or_definition'
    else:
        reason = None
    return _difference(before.approved_value, after.approved_value, reason)


def compare_limit(item):
    """Describe the numerical difference only for an edition-bound plan limit."""
    if not _identified(item):
        reason = 'source_edition_or_scope_unverified'
    elif item.source_verified is not True or item.limit_source_verified is not True:
        reason = 'applicable_limit_unverified'
    elif not all((item.limit_source, item.limit_edition, item.limit_date, item.limit_kind,
                  item.limit_scope, item.limit_definition, item.limit_applies_to_edition)):
        reason = 'applicable_limit_unverified'
    elif item.metric == 'FAR' and item.far_category_resolved is not True:
        reason = 'far_unit_inconsistency'
    elif item.limit_scope != item.scope:
        reason = 'incompatible_scope'
    elif item.limit_kind != 'plan_limit' or item.limit_definition != item.definition:
        reason = 'incompatible_limit_definition'
    elif item.limit_applies_to_edition != item.edition:
        reason = 'incompatible_edition'
    else:
        reason = None
    return _difference(item.plan_limit, item.approved_value, reason)
