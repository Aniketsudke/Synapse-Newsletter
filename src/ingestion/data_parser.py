import json
from pathlib import Path
from datetime import datetime


class DataParser:
    def __init__(self, data_path: Path) -> None:
        self.data_path = data_path

    def VivaDataParser(self,
    since: datetime | None = None,
    until: datetime | None = None,
    ) -> list[dict]:
        with self.data_path.open(encoding="utf-8") as f:
            raw = json.load(f)

        # ── Auto-detect JSON format ─────────────────────────────────────────
        # Format A: flat list of pre-parsed post dicts (raw_data.json style)
        # Format B: Viva Engage API nested graph  {"data": {"group": {...}}}
        if isinstance(raw, list):
            candidate_posts = raw          # already parsed — use directly
            use_flat = True
        else:
            threads_edges = (
                raw.get("data", {})
                .get("group", {})
                .get("feed", {})
                .get("threads", {})
                .get("edges", [])
            )
            candidate_posts = threads_edges
            use_flat = False

        posts = []
        for item in candidate_posts:
            if use_flat:
                # Flat format: item is already a post dict
                post = item
            else:
                # Viva graph format: item is an edge wrapper
                thread_node = item.get("node")
                if not thread_node:
                    continue
                post = self.parse_thread(thread_node)
                if post is None:
                    continue

            created_at = post.get("createdAt")
            if created_at:
                try:
                    created = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
                    if since and created <= since:
                        continue
                    if until and created > until:
                        continue
                except ValueError:
                    pass
            else:
                continue
            posts.append(post)
        return posts

    def parse_thread(self, thread_node: dict) -> dict:
        ts = thread_node["threadStarter"]
        thread_data = self._extract_message_data(ts)
        thread_data["createdAt"] = thread_node.get("createdAt")
        
        all_replies, max_depth = self._parse_replies_recursive(thread_node, "topLevelReplies")
        
        thread_data["replies"] = all_replies
        thread_data["replyCount"] = self._count_total_replies(all_replies)
        thread_data["depth"] = max_depth
        
        return thread_data

    def _parse_replies_recursive(self, parent_node: dict, replies_key: str, current_depth: int = 0) -> tuple[list[dict], int]:
        replies_conn = parent_node.get(replies_key, {})
        reply_edges = replies_conn.get("edges", [])
        
        all_nested_replies = []
        max_depth_reached = current_depth
        
        for edge in reply_edges:
            reply_node = edge.get("node")
            if not reply_node:
                continue
                
            reply_data = self._extract_message_data(reply_node)
            all_nested_replies.append(reply_data)
            
            next_depth = current_depth + 1
            if next_depth > max_depth_reached:
                max_depth_reached = next_depth
                
            for next_key in ["secondLevelReplies", "replies"]:
                if next_key in reply_node:
                    nested_replies, deeper_depth = self._parse_replies_recursive(reply_node, next_key, next_depth)
                    reply_data["replies"] = nested_replies
                    if deeper_depth > max_depth_reached:
                        max_depth_reached = deeper_depth
                    break 
                    
        return all_nested_replies, max_depth_reached

    def _count_total_replies(self, replies: list[dict]) -> int:
        count = len(replies)
        for r in replies:
            if "replies" in r:
                count += self._count_total_replies(r["replies"])
        return count

    def _extract_message_data(self, message_node: dict) -> dict:
        sender = message_node.get("sender", {})
        content = message_node.get("languageSpecificContent", {}).get("body", {}).get("serializedContentState", "")
        
        body_text = self._extract_body_text(content)
        
        attachments = message_node.get("attachments", {}).get("edges", [])
        links = self._extract_links(attachments)
        
        reactions_conn = message_node.get("reactionsConnection", {})
        meaningful_reactions = self._extract_reactions(reactions_conn)
        
        return {
            "id": message_node.get("id"),
            "authorName": sender.get("displayName"),
            "authorEmail": sender.get("email"),
            "authorJobTitle": sender.get("jobTitle"),
            "createdAt": message_node.get("createdAt"),
            "bodyText": body_text,
            "links": links,
            "reactions": meaningful_reactions
        }
    
    def _extract_body_text(self, content: str) -> str:
        if not content:
            return ""
        
        try:
            obj = json.loads(content)
            blocks = obj.get("blocks", [])
            
            parts: list[str] = []

            for block in blocks:
                raw_text = block.get("text", "")
                if not raw_text.strip():
                    continue
                parts.append(raw_text)

            return "\n".join(parts)

        except (json.JSONDecodeError, AttributeError, TypeError):
            return ""

    def _extract_links(self, attachments_edges: list) -> list[str]:
        links = []
        for edge in attachments_edges:
            node = edge.get("node", {})
            url = node.get("url", "")
            title = node.get("title", "")
            if url:
                links.append(f"[{title}]({url})" if title else url)
        return links

    def _extract_reactions(self, reactions_conn: dict) -> dict:
       
        meaningful_keys = ["totalCount",
           "likeCount", "loveCount", "celebrateCount", "starStruckCount",
           "thinkingCount", "takingNotesCount", "laughCount", "thankCount",
           "mindBlownCount" , "sadCount", "angryCount", "bullseyeCount", "praiseCount"
        ]
        
        extracted = {}
        for key in meaningful_keys:
            count = reactions_conn.get(key, 0)
            if count > 0:
                clean_key = key.replace("Count", "")
                extracted[clean_key] = count
        
        return extracted
