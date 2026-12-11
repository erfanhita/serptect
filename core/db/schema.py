"""
SerpTect — Relational Database Schema Definitions
"""

CREATE_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS tenants (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT UNIQUE NOT NULL,
    brand_name_fa TEXT NOT NULL,
    primary_domain TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    profile_json TEXT
);

CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id TEXT UNIQUE NOT NULL,
    tenant_slug TEXT NOT NULL,
    name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'IN_PROGRESS',
    current_stage TEXT NOT NULL DEFAULT 'ONBOARDING',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    metadata_json TEXT,
    FOREIGN KEY(tenant_slug) REFERENCES tenants(slug) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS workflow_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT UNIQUE NOT NULL,
    tenant_slug TEXT NOT NULL,
    project_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING',
    started_at TEXT NOT NULL,
    completed_at TEXT,
    summary_json TEXT,
    FOREIGN KEY(tenant_slug) REFERENCES tenants(slug) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS stage_states (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    stage_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING',
    idempotency_key TEXT,
    output_json TEXT,
    error_message TEXT,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(run_id) REFERENCES workflow_runs(run_id) ON DELETE CASCADE,
    UNIQUE(run_id, stage_id)
);

CREATE TABLE IF NOT EXISTS keywords_bank (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_slug TEXT NOT NULL,
    keyword TEXT NOT NULL,
    search_volume INTEGER,
    cpc_usd REAL,
    intent TEXT NOT NULL DEFAULT 'INFORMATIONAL',
    target_cluster TEXT DEFAULT 'General',
    data_provenance TEXT NOT NULL DEFAULT 'FIELD_OBSERVED',
    source_provider TEXT,
    created_at TEXT NOT NULL,
    parent_seed TEXT,
    keyword_role TEXT DEFAULT 'QUALIFIED_KEYWORD',
    competition TEXT,
    competition_index REAL,
    search_volume_source TEXT DEFAULT 'THIRD_PARTY_ESTIMATE',
    collection_date TEXT,
    gsc_clicks INTEGER DEFAULT 0,
    gsc_impressions INTEGER DEFAULT 0,
    gsc_ctr REAL DEFAULT 0.0,
    gsc_average_position REAL DEFAULT 0.0,
    gsc_start_date TEXT,
    gsc_end_date TEXT,
    gsc_page TEXT,
    gsc_country TEXT,
    gsc_device TEXT,
    gsc_search_type TEXT,
    gsc_sample_status TEXT,
    conversion_rate TEXT DEFAULT 'NOT_AVAILABLE',
    opportunity_score REAL DEFAULT 0.0,
    business_relevance REAL DEFAULT 0.0,
    geographic_relevance REAL DEFAULT 0.0,
    research_status TEXT DEFAULT 'COMPLETED',
    decision_reason TEXT,
    notes TEXT,
    updated_at TEXT,
    lineage_provenance TEXT DEFAULT 'UNKNOWN',
    competition_source TEXT,
    competition_collected_at TEXT,
    score_version TEXT DEFAULT 'v1.0',
    previous_opportunity_score REAL,
    FOREIGN KEY(tenant_slug) REFERENCES tenants(slug) ON DELETE CASCADE,
    UNIQUE(tenant_slug, keyword)
);

CREATE TABLE IF NOT EXISTS keyword_clusters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_slug TEXT NOT NULL,
    cluster_id TEXT NOT NULL,
    cluster_name TEXT NOT NULL,
    primary_intent TEXT NOT NULL,
    total_volume INTEGER DEFAULT 0,
    avg_cpc REAL DEFAULT 0.0,
    keyword_count INTEGER DEFAULT 0,
    cannibalization_warnings_json TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY(tenant_slug) REFERENCES tenants(slug) ON DELETE CASCADE,
    UNIQUE(tenant_slug, cluster_id)
);

CREATE TABLE IF NOT EXISTS quota_limits (
    provider TEXT PRIMARY KEY,
    daily_limit INTEGER NOT NULL,
    current_usage INTEGER NOT NULL DEFAULT 0,
    reset_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS quota_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    transaction_id TEXT UNIQUE NOT NULL,
    provider TEXT NOT NULL,
    tenant_slug TEXT NOT NULL,
    action TEXT NOT NULL,
    units INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'RESERVED',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    details_json TEXT
);

CREATE TABLE IF NOT EXISTS provider_cache (
    cache_key TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    query TEXT NOT NULL,
    target_market TEXT NOT NULL,
    response_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS artifacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_slug TEXT NOT NULL,
    project_id TEXT NOT NULL,
    artifact_type TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    file_path TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    change_summary TEXT,
    parent_version INTEGER,
    FOREIGN KEY(tenant_slug) REFERENCES tenants(slug) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS approvals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    approval_token TEXT UNIQUE NOT NULL,
    tenant_slug TEXT NOT NULL,
    action_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING',
    requested_at TEXT NOT NULL,
    decided_at TEXT,
    decided_by TEXT,
    payload_json TEXT
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    tenant_slug TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    status TEXT NOT NULL,
    details_json TEXT
);
CREATE TABLE IF NOT EXISTS drive_registry (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_slug TEXT NOT NULL,
    project_id TEXT NOT NULL,
    item_type TEXT NOT NULL,
    item_name TEXT NOT NULL,
    relative_path TEXT NOT NULL,
    drive_id TEXT,
    drive_url TEXT,
    parent_drive_id TEXT,
    mime_type TEXT,
    version INTEGER DEFAULT 1,
    sync_status TEXT NOT NULL DEFAULT 'PENDING',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(tenant_slug) REFERENCES tenants(slug) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS gsc_properties (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_slug TEXT NOT NULL,
    property_id TEXT NOT NULL,
    site_url TEXT NOT NULL,
    permission_level TEXT,
    connection_status TEXT NOT NULL,
    last_checked_at TEXT NOT NULL,
    notes TEXT,
    FOREIGN KEY(tenant_slug) REFERENCES tenants(slug) ON DELETE CASCADE,
    UNIQUE(tenant_slug, property_id)
);

CREATE TABLE IF NOT EXISTS seo_tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT UNIQUE NOT NULL,
    tenant_slug TEXT NOT NULL,
    project_id TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    category TEXT NOT NULL,
    priority TEXT NOT NULL DEFAULT 'MEDIUM',
    impact INTEGER DEFAULT 3,
    effort INTEGER DEFAULT 3,
    confidence INTEGER DEFAULT 4,
    urgency INTEGER DEFAULT 3,
    score REAL DEFAULT 0.0,
    status TEXT NOT NULL DEFAULT 'BACKLOG',
    owner TEXT DEFAULT 'UNASSIGNED',
    created_at TEXT NOT NULL,
    due_date TEXT,
    completed_at TEXT,
    dependencies_json TEXT DEFAULT '[]',
    related_keywords_json TEXT DEFAULT '[]',
    related_urls_json TEXT DEFAULT '[]',
    source_finding TEXT,
    approval_required INTEGER DEFAULT 0,
    artifact_refs_json TEXT DEFAULT '[]',
    completion_notes TEXT,
    FOREIGN KEY(tenant_slug) REFERENCES tenants(slug) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS keyword_mappings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    mapping_id TEXT UNIQUE NOT NULL,
    tenant_slug TEXT NOT NULL,
    project_id TEXT NOT NULL,
    keyword_id INTEGER,
    cluster_id TEXT,
    primary_keyword TEXT NOT NULL,
    secondary_keywords_json TEXT DEFAULT '[]',
    search_intent TEXT NOT NULL DEFAULT 'INFORMATIONAL',
    search_volume INTEGER DEFAULT 0,
    volume_source TEXT DEFAULT 'THIRD_PARTY_ESTIMATE',
    gsc_clicks INTEGER DEFAULT 0,
    gsc_impressions INTEGER DEFAULT 0,
    gsc_ctr REAL DEFAULT 0.0,
    gsc_position REAL DEFAULT 0.0,
    current_ranking_url TEXT,
    target_url TEXT,
    recommended_page_type TEXT NOT NULL DEFAULT 'BLOG_GUIDE',
    cannibalization_risk TEXT DEFAULT 'LOW',
    confidence REAL DEFAULT 0.8,
    evidence TEXT,
    status TEXT NOT NULL DEFAULT 'SUGGESTED',
    last_reviewed TEXT,
    notes TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(tenant_slug) REFERENCES tenants(slug) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS content_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    content_id TEXT UNIQUE NOT NULL,
    tenant_slug TEXT NOT NULL,
    project_id TEXT NOT NULL,
    title TEXT NOT NULL,
    content_type TEXT NOT NULL DEFAULT 'ARTICLE',
    primary_keyword TEXT NOT NULL,
    related_keywords_json TEXT DEFAULT '[]',
    cluster_id TEXT,
    target_url TEXT,
    search_intent TEXT NOT NULL DEFAULT 'INFORMATIONAL',
    brief_json TEXT,
    writer TEXT DEFAULT 'UNASSIGNED',
    editor TEXT DEFAULT 'UNASSIGNED',
    status TEXT NOT NULL DEFAULT 'IDEA',
    priority TEXT NOT NULL DEFAULT 'MEDIUM',
    due_date TEXT,
    word_count INTEGER DEFAULT 0,
    published_url TEXT,
    related_tasks_json TEXT DEFAULT '[]',
    related_artifacts_json TEXT DEFAULT '[]',
    notes TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(tenant_slug) REFERENCES tenants(slug) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS change_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT UNIQUE NOT NULL,
    tenant_slug TEXT NOT NULL,
    project_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    object_type TEXT NOT NULL,
    object_id TEXT NOT NULL,
    actor TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    previous_value_json TEXT,
    new_value_json TEXT,
    source TEXT NOT NULL,
    related_task_id TEXT,
    correlation_id TEXT,
    notes TEXT,
    FOREIGN KEY(tenant_slug) REFERENCES tenants(slug) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS client_communications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    communication_id TEXT UNIQUE NOT NULL,
    tenant_slug TEXT NOT NULL,
    project_id TEXT NOT NULL,
    date TEXT NOT NULL,
    communication_type TEXT NOT NULL,
    subject TEXT NOT NULL,
    summary TEXT NOT NULL,
    customer_request TEXT,
    decision TEXT,
    follow_up_task_id TEXT,
    due_date TEXT,
    related_artifact TEXT,
    notes TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY(tenant_slug) REFERENCES tenants(slug) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS seo_anomalies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    anomaly_id TEXT UNIQUE NOT NULL,
    tenant_slug TEXT NOT NULL,
    project_id TEXT NOT NULL,
    metric TEXT NOT NULL,
    detection_date TEXT NOT NULL,
    baseline_period TEXT NOT NULL,
    comparison_period TEXT NOT NULL,
    observed_change REAL NOT NULL,
    confidence REAL NOT NULL,
    evidence TEXT,
    possible_explanations TEXT,
    recommended_investigation TEXT,
    status TEXT NOT NULL DEFAULT 'NEW',
    created_at TEXT NOT NULL,
    FOREIGN KEY(tenant_slug) REFERENCES tenants(slug) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS monthly_performance (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    snapshot_id TEXT UNIQUE NOT NULL,
    tenant_slug TEXT NOT NULL,
    project_id TEXT NOT NULL,
    month_str TEXT NOT NULL,
    is_complete_month INTEGER DEFAULT 1,
    data_status TEXT NOT NULL DEFAULT 'MEASURED',
    organic_clicks INTEGER DEFAULT 0,
    impressions INTEGER DEFAULT 0,
    ctr REAL DEFAULT 0.0,
    average_position REAL DEFAULT 0.0,
    query_growth_pct REAL DEFAULT 0.0,
    tasks_completed INTEGER DEFAULT 0,
    content_published INTEGER DEFAULT 0,
    content_updated INTEGER DEFAULT 0,
    metrics_json TEXT,
    summary_notes TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY(tenant_slug) REFERENCES tenants(slug) ON DELETE CASCADE,
    UNIQUE(tenant_slug, project_id, month_str)
);

CREATE TABLE IF NOT EXISTS gsc_sync_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    snapshot_key TEXT UNIQUE NOT NULL,
    tenant_slug TEXT NOT NULL,
    property_id TEXT NOT NULL,
    period_days INTEGER NOT NULL DEFAULT 14,
    country_filter TEXT NOT NULL DEFAULT 'ALL',
    device_filter TEXT NOT NULL DEFAULT 'ALL',
    date_from TEXT NOT NULL,
    date_to TEXT NOT NULL,
    prior_from TEXT NOT NULL,
    prior_to TEXT NOT NULL,
    data_through_date TEXT,
    last_synced_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'SUCCESS',
    summary_json TEXT,
    FOREIGN KEY(tenant_slug) REFERENCES tenants(slug) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS gsc_daily_series (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_slug TEXT NOT NULL,
    property_id TEXT NOT NULL,
    metric_date TEXT NOT NULL,
    country_filter TEXT NOT NULL DEFAULT 'ALL',
    device_filter TEXT NOT NULL DEFAULT 'ALL',
    clicks INTEGER DEFAULT 0,
    impressions INTEGER DEFAULT 0,
    ctr REAL DEFAULT 0.0,
    position REAL DEFAULT 0.0,
    updated_at TEXT NOT NULL,
    UNIQUE(tenant_slug, property_id, metric_date, country_filter, device_filter)
);

CREATE TABLE IF NOT EXISTS gsc_dimension_metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    snapshot_key TEXT NOT NULL,
    tenant_slug TEXT NOT NULL,
    property_id TEXT NOT NULL,
    period_role TEXT NOT NULL,
    dim_type TEXT NOT NULL,
    dim_key TEXT NOT NULL,
    secondary_key TEXT NOT NULL DEFAULT '',
    clicks INTEGER DEFAULT 0,
    impressions INTEGER DEFAULT 0,
    ctr REAL DEFAULT 0.0,
    position REAL DEFAULT 0.0,
    updated_at TEXT NOT NULL,
    UNIQUE(snapshot_key, period_role, dim_type, dim_key, secondary_key)
);

CREATE TABLE IF NOT EXISTS gsc_url_inspections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_slug TEXT NOT NULL,
    property_id TEXT NOT NULL,
    url TEXT NOT NULL,
    indexing_state TEXT,
    coverage_state TEXT,
    last_crawl_time TEXT,
    crawled_as TEXT,
    google_canonical TEXT,
    user_declared_canonical TEXT,
    robots_state TEXT,
    status TEXT NOT NULL DEFAULT 'SUCCESS',
    inspected_at TEXT NOT NULL,
    raw_json TEXT,
    UNIQUE(tenant_slug, property_id, url)
);

CREATE TABLE IF NOT EXISTS gsc_sitemaps_cache (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_slug TEXT NOT NULL,
    property_id TEXT NOT NULL,
    path TEXT NOT NULL,
    last_submitted TEXT,
    is_pending INTEGER DEFAULT 0,
    is_sitemaps_index INTEGER DEFAULT 0,
    last_downloaded TEXT,
    warnings INTEGER DEFAULT 0,
    errors INTEGER DEFAULT 0,
    contents_json TEXT,
    synced_at TEXT NOT NULL,
    UNIQUE(tenant_slug, property_id, path)
);

-- Indices
CREATE INDEX IF NOT EXISTS idx_seo_tasks_tenant_proj ON seo_tasks(tenant_slug, project_id);
CREATE INDEX IF NOT EXISTS idx_seo_tasks_status ON seo_tasks(status);
CREATE INDEX IF NOT EXISTS idx_keyword_mappings_tenant_proj ON keyword_mappings(tenant_slug, project_id);
CREATE INDEX IF NOT EXISTS idx_keyword_mappings_status ON keyword_mappings(status);
CREATE INDEX IF NOT EXISTS idx_content_items_tenant_proj ON content_items(tenant_slug, project_id);
CREATE INDEX IF NOT EXISTS idx_content_items_status ON content_items(status);
CREATE INDEX IF NOT EXISTS idx_change_history_tenant ON change_history(tenant_slug, project_id);
CREATE INDEX IF NOT EXISTS idx_client_communications_tenant ON client_communications(tenant_slug, project_id);
CREATE INDEX IF NOT EXISTS idx_seo_anomalies_tenant ON seo_anomalies(tenant_slug, project_id);
CREATE INDEX IF NOT EXISTS idx_monthly_performance_tenant ON monthly_performance(tenant_slug, project_id);
CREATE INDEX IF NOT EXISTS idx_gsc_daily_series_lookup ON gsc_daily_series(tenant_slug, property_id, country_filter, device_filter, metric_date);
CREATE INDEX IF NOT EXISTS idx_gsc_dim_metrics_lookup ON gsc_dimension_metrics(snapshot_key, period_role, dim_type);
CREATE INDEX IF NOT EXISTS idx_gsc_inspections_lookup ON gsc_url_inspections(tenant_slug, property_id, inspected_at);
"""

CREATE_CRAWL_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS crawl_runs (
    run_id TEXT PRIMARY KEY,
    tenant_slug TEXT NOT NULL,
    engine TEXT NOT NULL,
    start_url TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'RUNNING',
    config_json TEXT DEFAULT '{}',
    job_dir TEXT,
    pid INTEGER,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    urls_discovered INTEGER DEFAULT 0,
    urls_crawled INTEGER DEFAULT 0,
    issues_count INTEGER DEFAULT 0,
    summary_json TEXT DEFAULT '{}',
    error_message TEXT
);

CREATE TABLE IF NOT EXISTS crawled_pages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    tenant_slug TEXT NOT NULL,
    url TEXT NOT NULL,
    final_url TEXT,
    status_code INTEGER NOT NULL,
    content_type TEXT DEFAULT 'text/html',
    response_time_ms REAL DEFAULT 0.0,
    size_bytes INTEGER DEFAULT 0,
    crawl_depth INTEGER DEFAULT 0,
    title TEXT DEFAULT '',
    title_length INTEGER DEFAULT 0,
    title_pixel_width INTEGER DEFAULT 0,
    meta_description TEXT DEFAULT '',
    meta_desc_length INTEGER DEFAULT 0,
    meta_desc_pixel_width INTEGER DEFAULT 0,
    h1_json TEXT DEFAULT '[]',
    h2_json TEXT DEFAULT '[]',
    headings_json TEXT DEFAULT '{}',
    canonical TEXT DEFAULT '',
    canonical_header TEXT DEFAULT '',
    meta_robots TEXT DEFAULT '',
    x_robots_tag TEXT DEFAULT '',
    blocked_by_robots_txt INTEGER DEFAULT 0,
    indexability TEXT DEFAULT 'Indexable',
    indexability_status TEXT DEFAULT '',
    redirect_url TEXT,
    is_redirect_loop INTEGER DEFAULT 0,
    word_count INTEGER DEFAULT 0,
    clean_text_hash TEXT DEFAULT '',
    simhash_64 TEXT DEFAULT '',
    text_html_ratio REAL DEFAULT 0.0,
    in_sitemap INTEGER DEFAULT 0,
    inlinks_count INTEGER DEFAULT 0,
    unique_inlinks_count INTEGER DEFAULT 0,
    outlinks_count INTEGER DEFAULT 0,
    external_outlinks_count INTEGER DEFAULT 0,
    hreflang_json TEXT DEFAULT '[]',
    pagination_json TEXT DEFAULT '{}',
    images_json TEXT DEFAULT '[]',
    images_missing_alt INTEGER DEFAULT 0,
    schemas_json TEXT DEFAULT '{}',
    security_headers_json TEXT DEFAULT '{}',
    js_rendered INTEGER DEFAULT 0,
    js_dependent INTEGER DEFAULT 0,
    js_diff_json TEXT,
    custom_extractions_json TEXT DEFAULT '{}',
    issues_json TEXT DEFAULT '[]',
    engine_source TEXT NOT NULL,
    data_provenance TEXT NOT NULL DEFAULT 'FIELD_OBSERVED',
    fetch_timestamp TEXT NOT NULL,
    FOREIGN KEY(run_id) REFERENCES crawl_runs(run_id) ON DELETE CASCADE,
    UNIQUE(run_id, url)
);

CREATE TABLE IF NOT EXISTS crawl_links (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    source_url TEXT NOT NULL,
    target_url TEXT NOT NULL,
    anchor_text TEXT DEFAULT '',
    rel TEXT DEFAULT '',
    is_internal INTEGER DEFAULT 1,
    is_nofollow INTEGER DEFAULT 0,
    zone TEXT DEFAULT 'body',
    FOREIGN KEY(run_id) REFERENCES crawl_runs(run_id) ON DELETE CASCADE,
    UNIQUE(run_id, source_url, target_url, zone)
);

CREATE TABLE IF NOT EXISTS crawl_redirects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    initial_url TEXT NOT NULL,
    hop_index INTEGER NOT NULL,
    from_url TEXT NOT NULL,
    to_url TEXT NOT NULL,
    status_code INTEGER NOT NULL,
    is_loop INTEGER DEFAULT 0,
    response_time_ms REAL DEFAULT 0.0,
    FOREIGN KEY(run_id) REFERENCES crawl_runs(run_id) ON DELETE CASCADE,
    UNIQUE(run_id, initial_url, hop_index)
);

CREATE TABLE IF NOT EXISTS crawl_issues (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    tenant_slug TEXT NOT NULL,
    finding_id TEXT NOT NULL,
    issue_id TEXT NOT NULL,
    category TEXT NOT NULL,
    issue_type TEXT NOT NULL,
    severity TEXT NOT NULL,
    url TEXT NOT NULL,
    status_code INTEGER,
    issue_summary TEXT NOT NULL,
    remediation TEXT DEFAULT '',
    data_provenance TEXT NOT NULL DEFAULT 'FIELD_OBSERVED',
    source TEXT NOT NULL,
    details_json TEXT DEFAULT '{}',
    FOREIGN KEY(run_id) REFERENCES crawl_runs(run_id) ON DELETE CASCADE,
    UNIQUE(run_id, finding_id)
);

CREATE INDEX IF NOT EXISTS idx_crawl_runs_tenant_started ON crawl_runs(tenant_slug, started_at);
CREATE INDEX IF NOT EXISTS idx_crawled_pages_run_status ON crawled_pages(run_id, status_code);
CREATE INDEX IF NOT EXISTS idx_crawled_pages_run_indexability ON crawled_pages(run_id, indexability);
CREATE INDEX IF NOT EXISTS idx_crawled_pages_run_hash ON crawled_pages(run_id, clean_text_hash);
CREATE INDEX IF NOT EXISTS idx_crawl_links_run_target ON crawl_links(run_id, target_url);
CREATE INDEX IF NOT EXISTS idx_crawl_links_run_source ON crawl_links(run_id, source_url);
CREATE INDEX IF NOT EXISTS idx_crawl_issues_run_sev ON crawl_issues(run_id, severity);
"""

CREATE_TABLES_SQL = CREATE_TABLES_SQL + "\n" + CREATE_CRAWL_TABLES_SQL

SEED_QUOTA_SQL = """
INSERT OR IGNORE INTO quota_limits (provider, daily_limit, current_usage, reset_at)
VALUES
    ('semrush', 20, 0, datetime('now', '+1 day')),
    ('kwfinder', 20, 0, datetime('now', '+1 day')),
    ('keywordtool', 1, 0, datetime('now', '+1 day')),
    ('motionarray', 10, 0, datetime('now', '+1 day'));
"""
