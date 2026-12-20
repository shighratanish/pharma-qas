"""
Web Scraper / Research Tool - uses Tavily Search API to pull current, external
context (e.g. regulatory guidance, recall notices, industry best practices) that
supplements the internal FAISS/RAG knowledge base during root-cause reasoning.
"""

import os
from tavily import TavilyClient


class PharmaWebScraper:
    def __init__(self, api_key=None):
        self.client = TavilyClient(api_key=api_key or os.environ.get("TAVILY_API_KEY"))

    def search(self, query, max_results=5, search_depth="advanced", include_answer=True):
        """General purpose web search."""
        response = self.client.search(
            query=query,
            max_results=max_results,
            search_depth=search_depth,
            include_answer=include_answer,
        )
        return response

    def search_regulatory_context(self, root_cause_category):
        """Look up current regulatory / industry guidance for a given deviation category."""
        query = (
            f"pharmaceutical manufacturing GMP guidance {root_cause_category} "
            f"batch deviation corrective action best practice"
        )
        return self.search(query, max_results=5)

    def search_equipment_advisory(self, equipment_keyword):
        """Look up recent recalls/advisories related to specific manufacturing equipment."""
        query = f"{equipment_keyword} pharmaceutical manufacturing equipment failure advisory recall"
        return self.search(query, max_results=5)

    def extract(self, urls):
        """Fetch and extract clean text content from specific URLs."""
        return self.client.extract(urls=urls)

    def format_results_for_llm(self, response):
        """Flatten a Tavily response into a compact context string for LLM prompts."""
        lines = []
        if response.get("answer"):
            lines.append(f"Summary: {response['answer']}")
        for r in response.get("results", []):
            lines.append(f"- {r.get('title')}: {r.get('content', '')[:300]} (source: {r.get('url')})")
        return "\n".join(lines)


if __name__ == "__main__":
    scraper = PharmaWebScraper()
    result = scraper.search_regulatory_context("Power Outage")
    print(scraper.format_results_for_llm(result))


RESEARCH_TOPICS = {
    "Regulatory requirements": "regulatory GMP pharmaceutical batch quality disposition investigation official guidance FDA EMA WHO",
    "Corrective and preventive actions": "official pharmaceutical GMP deviation investigation CAPA corrective preventive action FDA EMA WHO",
    "Visual quality inspection": "official pharmaceutical manufacturing visual inspection packaging defects guidance FDA EMA WHO",
    "Manufacturing process controls": "official pharmaceutical GMP process controls manufacture temperature humidity process deviations FDA EMA WHO",
}


def research_guidance(topic):
    """Only an approved generic topic goes to Tavily; uploaded text stays local."""
    response = PharmaWebScraper().search(
        RESEARCH_TOPICS[topic], max_results=3, search_depth="basic", include_answer=False
    )
    return [
        {"title": str(item.get("title") or "External guidance"), "url": item["url"],
         "content": str(item.get("content") or "")}
        for item in response.get("results", [])
        if str(item.get("url", "")).startswith(("https://", "http://"))
    ]
