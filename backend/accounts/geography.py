PROVINCES = (
    ('kigali', 'Kigali City'),
    ('northern', 'Northern'),
    ('southern', 'Southern'),
    ('eastern', 'Eastern'),
    ('western', 'Western'),
)

DISTRICTS_BY_PROVINCE = {
    'kigali': (
        'gasabo',
        'kicukiro',
        'nyarugenge',
    ),
    'northern': (
        'burera',
        'gakenke',
        'gicumbi',
        'musanze',
        'rulindo',
    ),
    'southern': (
        'gisagara',
        'huye',
        'kamonyi',
        'muhanga',
        'nyamagabe',
        'nyanza',
        'nyaruguru',
        'ruhango',
    ),
    'eastern': (
        'bugesera',
        'gatsibo',
        'kayonza',
        'kirehe',
        'ngoma',
        'nyagatare',
        'rwamagana',
    ),
    'western': (
        'karongi',
        'ngororero',
        'nyabihu',
        'nyamasheke',
        'rubavu',
        'rusizi',
        'rutsiro',
    ),
}

DISTRICTS = tuple(
    (district, district.replace('_', ' ').title())
    for districts in DISTRICTS_BY_PROVINCE.values()
    for district in districts
)
DISTRICT_TO_PROVINCE = {
    district: province
    for province, districts in DISTRICTS_BY_PROVINCE.items()
    for district in districts
}


def district_belongs_to_province(district, province):
    return district in DISTRICTS_BY_PROVINCE.get(province, ())


def election_contains_voter(election, voter):
    if election.scope == 'national':
        return True
    if election.scope == 'province':
        return bool(voter.province and voter.province == election.province)
    if election.scope == 'district':
        return bool(voter.district and voter.district == election.district)
    return False


def scope_user_queryset(queryset, election):
    if election.scope == 'province':
        return queryset.filter(province=election.province)
    if election.scope == 'district':
        return queryset.filter(district=election.district)
    return queryset


def geography_payload():
    return {
        'provinces': [
            {
                'code': code,
                'name': name,
                'districts': list(DISTRICTS_BY_PROVINCE[code]),
            }
            for code, name in PROVINCES
        ],
    }
