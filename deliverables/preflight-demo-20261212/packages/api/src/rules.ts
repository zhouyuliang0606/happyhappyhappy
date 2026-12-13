import fs from 'node:fs';
import path from 'node:path';
import { RULES_DIR } from './config.js';

export interface RuleInfo {
  id: string;
  name: string;
  category: string;
  tier: string;
  severity: string;
}

function readField(text: string, field: string): string {
  const match = text.match(new RegExp(`^${field}:\\s*(.+)$`, 'm'));
  return match ? match[1].replace(/^["']|["']$/g, '').trim() : '';
}

function loadCatalog(): RuleInfo[] {
  const rules: RuleInfo[] = [];
  const files = fs.existsSync(RULES_DIR)
    ? fs.readdirSync(RULES_DIR).filter((name) => name.endsWith('.yaml')).sort()
    : [];
  for (const file of files) {
    const text = fs.readFileSync(path.join(RULES_DIR, file), 'utf8');
    if (!/^\s*strategy:\s*[\w.-]+/m.test(text)) continue;
    const id = readField(text, 'id');
    const name = readField(text, 'name');
    if (!id || !name) continue;
    rules.push({
      id,
      name,
      category: readField(text, 'category'),
      tier: readField(text, 'tier') || 'R',
      severity: readField(text, 'severity') || readField(text, 'severity_base') || 'low',
    });
  }
  return rules.sort((a, b) => Number(a.id.startsWith('meta.')) - Number(b.id.startsWith('meta.')) || a.id.localeCompare(b.id));
}

export const RULE_CATALOG = loadCatalog();
export const RULE_IDS = new Set(RULE_CATALOG.map((rule) => rule.id));
