import json
import logging
import urllib.request
import urllib.parse
from xml.etree import ElementTree

log = logging.getLogger(__name__)

NCBI_BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


def search_pubmed(query, max_results=10):
    """Search PubMed for articles matching a query."""
    params = urllib.parse.urlencode({
        "db": "pubmed",
        "term": query,
        "retmax": max_results,
        "retmode": "json",
        "sort": "relevance",
    })
    url = f"{NCBI_BASE}/esearch.fcgi?{params}"

    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            data = json.loads(resp.read().decode())

        id_list = data.get("esearchresult", {}).get("idlist", [])
        if not id_list:
            return []

        return fetch_article_details(id_list)
    except Exception as e:
        log.error("PubMed search failed: %s", str(e))
        return []


def fetch_article_details(pmids):
    """Fetch article details for given PubMed IDs."""
    params = urllib.parse.urlencode({
        "db": "pubmed",
        "id": ",".join(pmids),
        "retmode": "xml",
    })
    url = f"{NCBI_BASE}/efetch.fcgi?{params}"

    try:
        with urllib.request.urlopen(url, timeout=15) as resp:
            xml_data = resp.read().decode()

        root = ElementTree.fromstring(xml_data)
        articles = []

        for article in root.findall(".//PubmedArticle"):
            pmid = article.findtext(".//PMID", "")
            title = article.findtext(".//ArticleTitle", "")
            abstract = article.findtext(".//AbstractText", "")
            journal = article.findtext(".//Journal/Title", "")
            year = article.findtext(".//PubDate/Year", "")

            authors = []
            for author in article.findall(".//Author"):
                last = author.findtext("LastName", "")
                first = author.findtext("ForeName", "")
                if last:
                    authors.append(f"{last} {first}".strip())

            articles.append({
                "pmid": pmid,
                "title": title,
                "abstract": abstract[:500] if abstract else "",
                "journal": journal,
                "year": year,
                "authors": authors[:5],  # First 5 authors
                "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            })

        return articles
    except Exception as e:
        log.error("PubMed fetch failed: %s", str(e))
        return []


def search_variant_literature(gene, hgvsc=None, max_results=10):
    """Search for literature related to a specific variant."""
    queries = []

    # Gene-specific search
    if gene:
        queries.append(f"{gene}[Gene] AND variant")

    # HGVSc-specific search (more precise)
    if hgvsc:
        queries.append(f'"{hgvsc}"')

    # Combine with OR for broader results
    if gene and hgvsc:
        query = f'({gene}[Gene] AND variant) OR "{hgvsc}"'
    elif gene:
        query = f"{gene}[Gene] AND (variant OR mutation OR pathogenic)"
    elif hgvsc:
        query = f'"{hgvsc}"'
    else:
        return []

    return search_pubmed(query, max_results)
