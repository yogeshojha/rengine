"""Software inference: named products and NVD match confidence."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

MAX_COMPONENTS_PER_ASSET = 60
MAX_MATCHES_PER_SCAN = 200_000
MAX_PRODUCT = 200
MAX_VENDOR = 200
MAX_NAME = 120
MAX_VERSION = 64
MAX_CPE = 300
MAX_CHECK_ID = 200


class VersionSource(StrEnum):
    BANNER = "banner"
    FINGERPRINT = "fingerprint"
    CHECK = "check"


VERSION_SOURCE_LABELS: dict[str, str] = {
    VersionSource.BANNER.value: "Server header",
    VersionSource.FINGERPRINT.value: "Fingerprint",
    VersionSource.CHECK.value: "Fingerprint template",
}


class RangeSource(StrEnum):
    NVD = "nvd"
    RECORD = "record"


RANGE_SOURCE_LABELS: dict[str, str] = {
    RangeSource.NVD.value: "NVD",
    RangeSource.RECORD.value: "CVE record",
}

RANGE_SOURCE_HELP: dict[str, str] = {
    RangeSource.NVD.value: "The affected versions NVD states for the CVE.",
    RangeSource.RECORD.value: (
        "The affected versions the CVE's publisher states. NVD has not analysed this CVE."
    ),
}


class Caveat(StrEnum):
    BACKPORT = "backport"
    CONDITIONAL = "conditional"
    FINGERPRINT = "fingerprint"
    COARSE = "coarse"


CAVEAT_LABELS: dict[str, str] = {
    Caveat.BACKPORT.value: "Distribution build",
    Caveat.CONDITIONAL.value: "Conditional",
    Caveat.FINGERPRINT.value: "Fingerprinted version",
    Caveat.COARSE.value: "Major version only",
}

CAVEAT_HELP: dict[str, str] = {
    Caveat.BACKPORT.value: (
        "Distribution build detected. Security fixes may retain the original version number."
    ),
    Caveat.CONDITIONAL.value: (
        "NVD lists an additional component that was not identified on this asset."
    ),
    Caveat.FINGERPRINT.value: ("The version was read from the page body."),
    Caveat.COARSE.value: (
        "Only a major version was reported. The match covers every release in that series."
    ),
}

CAVEAT_ORDER: tuple[str, ...] = tuple(c.value for c in Caveat)


class Confidence(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


CONFIDENCE_LABELS: dict[str, str] = {
    Confidence.HIGH.value: "High",
    Confidence.MEDIUM.value: "Medium",
    Confidence.LOW.value: "Low",
}

CONFIDENCE_HELP: dict[str, str] = {
    Confidence.HIGH.value: "The server stated the version and NVD names no further condition.",
    Confidence.MEDIUM.value: "One part of the match is unverified.",
    Confidence.LOW.value: "Two or more parts of the match are unverified.",
}

CONFIDENCE_ORDER: tuple[str, ...] = tuple(c.value for c in Confidence)

# a version whose leading number is this far above the product's median is a misread
OUTLIER_FACTOR = 5
OUTLIER_SPAN = 5

MEDIUM_CAVEATS = 1
LOW_CAVEATS = 2


@dataclass(frozen=True)
class SoftwareProduct:
    """One name a tool reports, the NVD pair it is filed under, and the other pairs NVD has filed it under."""

    key: str
    product: str
    vendor: str | None = None
    other_pairs: tuple[tuple[str, str], ...] = ()


_IIS_PAIRS = (("microsoft", "internet_information_server"),)

# ---------- servers and runtimes ----------

_SERVERS: tuple[SoftwareProduct, ...] = (
    SoftwareProduct("nginx", "nginx"),
    SoftwareProduct("apache", "http_server", "apache"),
    SoftwareProduct("apache_http_server", "http_server", "apache"),
    SoftwareProduct("openresty", "openresty", "openresty"),
    SoftwareProduct("iis", "internet_information_services", "microsoft", _IIS_PAIRS),
    SoftwareProduct(
        "microsoft_iis", "internet_information_services", "microsoft", _IIS_PAIRS
    ),
    SoftwareProduct("litespeed", "litespeed_web_server", "litespeedtech"),
    SoftwareProduct("openlitespeed", "openlitespeed", "litespeedtech"),
    SoftwareProduct("tomcat", "tomcat", "apache"),
    SoftwareProduct("apache_tomcat", "tomcat", "apache"),
    SoftwareProduct("jetty", "jetty"),
    SoftwareProduct("varnish", "varnish"),
    SoftwareProduct("squid", "squid"),
    SoftwareProduct("haproxy", "haproxy", "haproxy"),
    SoftwareProduct("traefik", "traefik", "traefik"),
    SoftwareProduct("caddy", "caddy", "caddyserver"),
    SoftwareProduct("envoy", "envoy", "envoyproxy"),
    SoftwareProduct("apache_apisix", "apisix", "apache"),
    SoftwareProduct("apisix", "apisix", "apache"),
    SoftwareProduct("exim", "exim", "exim"),
    SoftwareProduct("postfix", "postfix", "postfix"),
    SoftwareProduct("dovecot", "dovecot", "dovecot"),
    SoftwareProduct("openssh", "openssh", "openbsd"),
    SoftwareProduct("proftpd", "proftpd", "proftpd"),
    SoftwareProduct("vsftpd", "vsftpd", "beasts", (("vsftpd_project", "vsftpd"),)),
    SoftwareProduct("phusion_passenger", "phusion_passenger"),
    SoftwareProduct("twistedweb", "twistedweb", "twistedmatrix"),
)

# ---------- languages and libraries shipped with the server ----------

_RUNTIMES: tuple[SoftwareProduct, ...] = (
    SoftwareProduct("php", "php"),
    SoftwareProduct("perl", "perl"),
    SoftwareProduct("python", "python", "python"),
    SoftwareProduct("openssl", "openssl"),
    SoftwareProduct("microsoft_asp.net", "asp.net", "microsoft"),
    SoftwareProduct("asp.net", "asp.net", "microsoft"),
    SoftwareProduct("mod_perl", "mod_perl", "apache"),
    SoftwareProduct("mod_wsgi", "mod_wsgi", "modwsgi"),
    SoftwareProduct("node.js", "node.js", "nodejs"),
    SoftwareProduct("express", "express", "openjsf"),
)

# ---------- applications ----------

_APPS: tuple[SoftwareProduct, ...] = (
    SoftwareProduct("wordpress", "wordpress", "wordpress"),
    SoftwareProduct("drupal", "drupal", "drupal"),
    SoftwareProduct("joomla", "joomla\\!", "joomla"),
    SoftwareProduct("moodle", "moodle", "moodle"),
    SoftwareProduct("phpmyadmin", "phpmyadmin", "phpmyadmin"),
    SoftwareProduct("webmin", "webmin", "webmin"),
    SoftwareProduct("cpanel", "cpanel", "cpanel"),
    SoftwareProduct("plesk", "plesk", "plesk"),
    SoftwareProduct("typo3", "typo3", "typo3"),
    SoftwareProduct(
        "magento",
        "magento",
        "adobe",
        (("magento", "magento"), ("adobe", "magento_open_source")),
    ),
    SoftwareProduct("jenkins", "jenkins", "jenkins"),
    SoftwareProduct("grafana", "grafana", "grafana"),
    SoftwareProduct("keycloak", "keycloak", "redhat"),
    SoftwareProduct("strapi", "strapi", "strapi"),
    SoftwareProduct("gitlab", "gitlab", "gitlab"),
    SoftwareProduct(
        "confluence",
        "confluence",
        "atlassian",
        (("atlassian", "confluence_server"), ("atlassian", "confluence_data_center")),
    ),
    SoftwareProduct(
        "jira",
        "jira",
        "atlassian",
        (
            ("atlassian", "jira_server"),
            ("atlassian", "jira_data_center"),
            ("atlassian", "jira_software_data_center"),
            ("atlassian", "jira_server_and_data_center"),
        ),
    ),
    SoftwareProduct(
        "zimbra",
        "zimbra_collaboration_suite",
        "zimbra",
        (("synacor", "zimbra_collaboration_suite"), ("zimbra", "zimbra")),
    ),
    SoftwareProduct("roundcube", "webmail", "roundcube"),
    SoftwareProduct("nextcloud", "nextcloud_server", "nextcloud"),
    SoftwareProduct("n8n", "n8n", "n8n"),
    SoftwareProduct("modoboa", "modoboa", "modoboa"),
    SoftwareProduct("jumpserver", "jumpserver", "fit2cloud"),
)

# ---------- wordpress plugins and themes ----------

_PLUGINS: tuple[SoftwareProduct, ...] = (
    SoftwareProduct("contact_form_7", "contact_form_7", "rocklobster"),
    SoftwareProduct("yoast_seo", "yoast_seo", "yoast"),
    SoftwareProduct("slider_revolution", "slider_revolution", "themepunch"),
    SoftwareProduct("wpml", "wpml", "wpml"),
    SoftwareProduct("all_in_one_seo", "all_in_one_seo", "aioseo"),
    SoftwareProduct("all_in_one_seo_pack", "all_in_one_seo_pack", "semperplugins"),
    SoftwareProduct("woocommerce", "woocommerce"),
    SoftwareProduct("elementor", "website_builder", "elementor"),
    SoftwareProduct("addtoany_share_buttons", "addtoany_share_buttons", "addtoany"),
    SoftwareProduct("monsterinsights", "monsterinsights", "monsterinsights"),
    SoftwareProduct("divi", "divi", "elegantthemes"),
    SoftwareProduct(
        "advanced_custom_fields", "advanced_custom_fields", "advancedcustomfields"
    ),
    SoftwareProduct("max_mega_menu", "max_mega_menu", "megamenu"),
    SoftwareProduct("download_monitor", "download_monitor"),
    SoftwareProduct("tablepress", "tablepress", "tablepress"),
    SoftwareProduct("layerslider", "layerslider", "kreaturamedia"),
)

# ---------- front-end libraries ----------

_LIBRARIES: tuple[SoftwareProduct, ...] = (
    SoftwareProduct("jquery", "jquery", "jquery"),
    SoftwareProduct("jquery_ui", "jquery_ui", "jqueryui"),
    SoftwareProduct("bootstrap", "bootstrap", "getbootstrap"),
    SoftwareProduct("chart.js", "chart.js", "chartjs"),
    SoftwareProduct("mathjax", "mathjax", "mathjax"),
    SoftwareProduct("lodash", "lodash", "lodash"),
    SoftwareProduct("moment.js", "moment", "momentjs"),
    SoftwareProduct("next.js", "next.js", "vercel"),
    SoftwareProduct("angular", "angular", "angular"),
    SoftwareProduct("axios", "axios", "axios"),
)

PRODUCTS: tuple[SoftwareProduct, ...] = (
    *_SERVERS,
    *_RUNTIMES,
    *_APPS,
    *_PLUGINS,
    *_LIBRARIES,
)

PRODUCTS_BY_KEY: dict[str, SoftwareProduct] = {p.key: p for p in PRODUCTS}

PRODUCT_PAIRS: frozenset[tuple[str, str]] = frozenset(
    (p.vendor, p.product) for p in PRODUCTS if p.vendor
) | frozenset(pair for p in PRODUCTS for pair in p.other_pairs)
UNVENDORED_PRODUCTS: frozenset[str] = frozenset(
    p.product for p in PRODUCTS if p.vendor is None
)
FILED_UNDER: dict[tuple[str, str], tuple[str, str]] = {
    pair: (p.vendor, p.product) for p in PRODUCTS if p.vendor for pair in p.other_pairs
}
PRODUCTS_BY_PAIR: dict[tuple[str, str], SoftwareProduct] = {
    (p.vendor, p.product): p for p in PRODUCTS if p.vendor
}
_UNVENDORED_BY_PRODUCT: dict[str, SoftwareProduct] = {
    p.product: p for p in PRODUCTS if p.vendor is None
}


def known_pair(vendor: str, product: str) -> bool:
    """Whether the match reads this NVD pair."""
    return (vendor, product) in PRODUCT_PAIRS or product in UNVENDORED_PRODUCTS


def canonical_pair(vendor: str, product: str) -> tuple[str, str] | None:
    """The pair the match files a known NVD pair under; None for a pair it does not read."""
    filed = FILED_UNDER.get((vendor, product))
    if filed is not None:
        return filed
    return (vendor, product) if known_pair(vendor, product) else None


def product_for_pair(vendor: str, product: str) -> SoftwareProduct | None:
    """The product the match files a known NVD pair under; None for a pair it does not read."""
    filed = canonical_pair(vendor, product)
    if filed is None:
        return None
    return PRODUCTS_BY_PAIR.get(filed) or _UNVENDORED_BY_PRODUCT.get(product)


# ---------- how a CVE's publisher names a product ----------

# (nvd vendor, nvd product, record vendor, record product); a trailing " *" is a prefix
CVE_RECORD_NAMES: tuple[tuple[str, str, str, str], ...] = (
    # servers and runtimes
    ("apache", "http_server", "apache software foundation", "apache http server"),
    ("apache", "tomcat", "apache software foundation", "apache tomcat"),
    ("apache", "apisix", "apache software foundation", "apache apisix"),
    ("openresty", "openresty", "openresty", "openresty"),
    ("litespeedtech", "litespeed_web_server", "litespeedtech", "litespeed web server"),
    ("eclipse", "jetty", "eclipse foundation", "eclipse jetty"),
    ("eclipse", "jetty", "eclipse foundation", "jetty"),
    ("eclipse", "jetty", "eclipse", "jetty.project"),
    ("eclipse", "jetty", "jetty", "jetty.project"),
    ("squid-cache", "squid", "squid-cache", "squid"),
    ("haproxy", "haproxy", "haproxy", "haproxy"),
    ("traefik", "traefik", "traefik", "traefik"),
    ("caddyserver", "caddy", "caddyserver", "caddy"),
    ("envoyproxy", "envoy", "envoyproxy", "envoy"),
    ("exim", "exim", "exim", "exim"),
    ("postfix", "postfix", "postfix", "postfix"),
    ("dovecot", "dovecot", "open-xchange gmbh", "ox dovecot ce"),
    ("openbsd", "openssh", "openbsd", "openssh"),
    ("proftpd", "proftpd", "proftpd", "proftpd"),
    ("proftpd", "proftpd", "proftpd project", "proftpd"),
    ("beasts", "vsftpd", "vsftpd", "vsftpd"),
    ("php", "php", "php group", "php"),
    ("php", "php", "php", "php"),
    ("perl", "perl", "perl", "perl"),
    ("python", "python", "python software foundation", "cpython"),
    ("openssl", "openssl", "openssl", "openssl"),
    ("nodejs", "node.js", "nodejs", "node"),
    ("openjsf", "express", "expressjs", "express"),
    ("openjsf", "express", "express", "express"),
    # applications
    ("wordpress", "wordpress", "wordpress", "wordpress"),
    ("wordpress", "wordpress", "wordpress foundation", "wordpress"),
    ("drupal", "drupal", "drupal", "drupal core"),
    ("joomla", "joomla\\!", "joomla! project", "joomla! cms"),
    ("moodle", "moodle", "moodle", "moodle"),
    ("moodle", "moodle", "moodle project", "moodle"),
    ("phpmyadmin", "phpmyadmin", "phpmyadmin", "phpmyadmin"),
    ("webmin", "webmin", "webmin", "webmin"),
    ("cpanel", "cpanel", "webpros", "cpanel"),
    ("plesk", "plesk", "plesk", "plesk"),
    ("typo3", "typo3", "typo3", "typo3"),
    ("typo3", "typo3", "typo3", "typo3 cms"),
    ("adobe", "magento", "adobe", "magento open source"),
    ("adobe", "magento", "adobe", "adobe commerce"),
    ("jenkins", "jenkins", "jenkins project", "jenkins"),
    ("grafana", "grafana", "grafana", "grafana"),
    ("grafana", "grafana", "grafana", "grafana oss"),
    ("grafana", "grafana", "grafana", "grafana enterprise"),
    ("grafana", "grafana", "grafana", "grafana/grafana"),
    ("grafana", "grafana", "grafana", "grafana/grafana-enterprise"),
    ("redhat", "keycloak", "red hat", "red hat build of keycloak *"),
    ("strapi", "strapi", "strapi", "strapi"),
    ("gitlab", "gitlab", "gitlab", "gitlab"),
    ("atlassian", "confluence", "atlassian", "confluence data center"),
    ("atlassian", "confluence", "atlassian", "confluence server"),
    ("atlassian", "jira", "atlassian", "jira software data center"),
    ("atlassian", "jira", "atlassian", "jira software server"),
    ("atlassian", "jira", "atlassian", "jira core data center"),
    ("atlassian", "jira", "atlassian", "jira core server"),
    ("zimbra", "zimbra_collaboration_suite", "zimbra", "zimbra collaboration suite"),
    (
        "zimbra",
        "zimbra_collaboration_suite",
        "zimbra",
        "zimbra collaboration suite (zcs)",
    ),
    ("zimbra", "zimbra_collaboration_suite", "zimbra", "collaboration"),
    ("zimbra", "zimbra_collaboration_suite", "synacor", "zimbra collaboration"),
    ("roundcube", "webmail", "roundcube", "webmail"),
    ("n8n", "n8n", "n8n-io", "n8n"),
    ("n8n", "n8n", "n8n", "n8n"),
    ("modoboa", "modoboa", "modoboa", "modoboa"),
    ("fit2cloud", "jumpserver", "jumpserver", "jumpserver"),
    # wordpress plugins and themes
    ("rocklobster", "contact_form_7", "rocklobsterinc", "contact form 7"),
    ("yoast", "yoast_seo", "yoast", "yoast seo"),
    ("themepunch", "slider_revolution", "revolution slider", "slider revolution"),
    ("themepunch", "slider_revolution", "themepunch ohg", "slider revolution"),
    ("wpml", "wpml", "wpml", "wpml"),
    ("wpml", "wpml", "wpml", "wpml multilingual cms"),
    ("aioseo", "all_in_one_seo", "smub", "all in one seo"),
    ("semperplugins", "all_in_one_seo_pack", "syed balkhi", "all in one seo pack"),
    ("woocommerce", "woocommerce", "automattic", "woocommerce"),
    ("woocommerce", "woocommerce", "woocommerce", "woocommerce"),
    ("elementor", "website_builder", "elementor", "elementor website builder"),
    ("elementor", "website_builder", "elemntor", "elementor website builder"),
    ("monsterinsights", "monsterinsights", "chriscct7", "monsterinsights"),
    ("elegantthemes", "divi", "elegant themes", "divi"),
    ("megamenu", "max_mega_menu", "megamenu", "max mega menu"),
    ("wpchill", "download_monitor", "wpchill", "download monitor"),
    ("tablepress", "tablepress", "tobiasbg", "tablepress"),
    ("tablepress", "tablepress", "tablepress", "tablepress"),
    ("kreaturamedia", "layerslider", "layerslider", "layerslider"),
    # front-end libraries
    ("getbootstrap", "bootstrap", "twbs", "bootstrap"),
    ("lodash", "lodash", "lodash", "lodash"),
    ("lodash", "lodash", "lodash", "lodash-es"),
    ("lodash", "lodash", "lodash", "lodash-amd"),
    ("momentjs", "moment", "moment", "moment"),
    ("vercel", "next.js", "vercel", "next.js"),
    ("vercel", "next.js", "vercel", "next"),
    ("angular", "angular", "angular", "angular"),
    ("axios", "axios", "axios", "axios"),
)

# a plugin's tagline after its name
_RECORD_TAIL = re.compile(r"\s+(?:\u2013|\u2014|\|)\s.*$")
_PREFIX = " *"


def record_name(text: str) -> str:
    """A publisher's vendor or product name, as the map keys it."""
    value = " ".join((text or "").lower().split())
    return _RECORD_TAIL.sub("", value)


RECORD_NAMES_BY_KEY: dict[tuple[str, str], tuple[str, str]] = {
    (vendor, product): (nvd_vendor, nvd_product)
    for nvd_vendor, nvd_product, vendor, product in CVE_RECORD_NAMES
    if not product.endswith(_PREFIX)
}
RECORD_NAME_PREFIXES: tuple[tuple[str, str, tuple[str, str]], ...] = tuple(
    (vendor, product.removesuffix(_PREFIX), (nvd_vendor, nvd_product))
    for nvd_vendor, nvd_product, vendor, product in CVE_RECORD_NAMES
    if product.endswith(_PREFIX)
)


def record_pair(vendor: str, product: str) -> tuple[str, str] | None:
    """The NVD pair a publisher's names map to; None for a name the map does not hold."""
    key = (record_name(vendor), record_name(product))
    found = RECORD_NAMES_BY_KEY.get(key)
    if found is not None:
        return found
    for prefix_vendor, prefix, pair in RECORD_NAME_PREFIXES:
        if key[0] == prefix_vendor and key[1].startswith(prefix):
            return pair
    return None
