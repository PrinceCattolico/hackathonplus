INSERT OR IGNORE INTO sources (name, feed_type, feed_url) VALUES
('UK Curated Directory', 'manual', '');

INSERT OR IGNORE INTO opportunities (
    fingerprint, source_id, title, organization, category, prize_amount, currency,
    deadline_date, is_remote, location, eligibility, url, description
) VALUES
(
    'uk-london-open-data-hack',
    (SELECT id FROM sources WHERE name = 'UK Curated Directory'),
    'London Open Data & AI Hackathon',
    'Civic Tech UK',
    'hackathon',
    15000,
    'GBP',
    date('now', '+6 days'),
    0,
    'London, UK (Hybrid)',
    'UK students, developers, and data engineers',
    'https://devpost.com/hackathons',
    'Build public-interest tools in Python and SQL using UK open transit, housing, and council datasets.'
),
(
    'uk-midlands-student-hack',
    (SELECT id FROM sources WHERE name = 'UK Curated Directory'),
    'Midlands Python & Cloud Student Hackathon',
    'East Midlands Tech Guild',
    'hackathon',
    6000,
    'GBP',
    date('now', '+12 days'),
    1,
    'Northampton & Birmingham, UK (Online)',
    'UK university students and recent graduates',
    'https://devpost.com/hackathons',
    '48-hour build sprint focused on automation, local UK APIs, SQL analytics, and developer tools.'
),
(
    'uk-innovate-software-microgrant',
    (SELECT id FROM sources WHERE name = 'UK Curated Directory'),
    'UK Open-Source Software Microgrant',
    'UKRI / Innovate UK',
    'grant',
    10000,
    'GBP',
    date('now', '+18 days'),
    1,
    'United Kingdom (Remote)',
    'UK-based independent developers and early-stage builders',
    'https://www.ukri.org/opportunity/',
    'Seed funding for open-source data libraries, SQLite tooling, and public-sector automation projects in the UK.'
),
(
    'uk-stem-bcs-scholarship',
    (SELECT id FROM sources WHERE name = 'UK Curated Directory'),
    'UK Computing & Data Engineering Bursary',
    'British Computing Alliance',
    'scholarship',
    4000,
    'GBP',
    date('now', '+26 days'),
    1,
    'United Kingdom',
    'UK undergraduate and postgraduate CS / Data Science students',
    'https://www.ucas.com/finance/scholarships-grants-and-bursaries',
    'Annual bursary supporting UK students building public software and data engineering portfolios.'
),
(
    'uk-manchester-fintech-bounty',
    (SELECT id FROM sources WHERE name = 'UK Curated Directory'),
    'UK Open Banking SQLite & CLI Bounty',
    'North West FinTech Lab',
    'bounty',
    3000,
    'GBP',
    date('now', '+15 days'),
    1,
    'Manchester, UK (Remote)',
    'UK-resident contributors and small teams',
    'https://github.com/topics/hackathons',
    'Build a Python CSV/Open-Banking transaction normalizer and recurring-spend SQL detector.'
),
(
    'uk-edinburgh-climate-fellowship',
    (SELECT id FROM sources WHERE name = 'UK Curated Directory'),
    'UK Public Data & Climate Analytics Fellowship',
    'Scottish Data Institute',
    'fellowship',
    12000,
    'GBP',
    date('now', '+40 days'),
    1,
    'Edinburgh, UK (Hybrid / Remote UK)',
    'Early-career UK analysts and Python/SQL engineers',
    'https://www.ukri.org/opportunity/',
    '12-week paid UK fellowship analyzing public energy and environmental telemetry with Python and SQL.'
);

INSERT OR IGNORE INTO tags (name) VALUES
('uk'), ('python'), ('sql'), ('ai'), ('open-source'), ('students'), ('data'), ('remote');

INSERT OR IGNORE INTO opportunity_tags (opportunity_id, tag_id)
SELECT o.id, t.id FROM opportunities o, tags t
WHERE (o.fingerprint = 'uk-london-open-data-hack' AND t.name IN ('uk', 'python', 'sql', 'ai', 'data'))
   OR (o.fingerprint = 'uk-midlands-student-hack' AND t.name IN ('uk', 'python', 'students', 'remote'))
   OR (o.fingerprint = 'uk-innovate-software-microgrant' AND t.name IN ('uk', 'open-source', 'python', 'remote'))
   OR (o.fingerprint = 'uk-stem-bcs-scholarship' AND t.name IN ('uk', 'students', 'python', 'data'))
   OR (o.fingerprint = 'uk-manchester-fintech-bounty' AND t.name IN ('uk', 'python', 'sql', 'open-source'))
   OR (o.fingerprint = 'uk-edinburgh-climate-fellowship' AND t.name IN ('uk', 'sql', 'python', 'data', 'remote'));

INSERT OR IGNORE INTO saved_bookmarks (opportunity_id, status, notes)
SELECT id, 'in_progress', 'Strong fit for Python + SQL portfolio'
FROM opportunities WHERE fingerprint = 'uk-london-open-data-hack';

INSERT OR IGNORE INTO saved_bookmarks (opportunity_id, status, notes)
SELECT id, 'bookmarked', 'Midlands hackathon near Northampton'
FROM opportunities WHERE fingerprint = 'uk-midlands-student-hack';
