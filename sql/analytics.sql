-- [query: funding_by_category]

SELECT
    category,
    COUNT(*) AS open_opportunities,
    ROUND(SUM(prize_amount), 2) AS total_funding_pool,
    ROUND(AVG(prize_amount), 2) AS avg_award,
    ROUND(MAX(prize_amount), 2) AS top_award
FROM v_opportunities_enriched
WHERE urgency != 'expired'
GROUP BY category
ORDER BY total_funding_pool DESC, open_opportunities DESC;

-- [query: monthly_deadline_calendar]

SELECT
    strftime('%Y-%m', deadline_date) AS deadline_month,
    COUNT(*) AS total_deadlines,
    SUM(CASE WHEN bookmark_status != '' THEN 1 ELSE 0 END) AS saved_count,
    ROUND(SUM(prize_amount), 2) AS month_prize_pool
FROM v_opportunities_enriched
WHERE urgency != 'expired'
GROUP BY strftime('%Y-%m', deadline_date)
ORDER BY deadline_month ASC;

-- [query: saved_pipeline]

SELECT
    id,
    title,
    organization,
    category,
    prize_amount,
    deadline_date,
    days_remaining,
    urgency,
    bookmark_status,
    bookmark_notes,
    url
FROM v_opportunities_enriched
WHERE bookmark_status != ''
ORDER BY deadline_date ASC;

-- [query: top_tags_open]

SELECT
    t.name AS tag,
    COUNT(*) AS open_count,
    ROUND(SUM(o.prize_amount), 2) AS total_prize_pool
FROM opportunity_tags ot
JOIN tags t ON t.id = ot.tag_id
JOIN v_opportunities_enriched o ON o.id = ot.opportunity_id
WHERE o.urgency != 'expired'
GROUP BY t.id, t.name
ORDER BY open_count DESC, total_prize_pool DESC
LIMIT 12;
