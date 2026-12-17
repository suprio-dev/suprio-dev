import fs from 'node:fs/promises';
const dir = new URL('./', import.meta.url);
const cfg = JSON.parse(await fs.readFile(new URL('config.json', dir), 'utf8'));
const token = process.env.GITHUB_TOKEN;
if (!token) { console.log('No GITHUB_TOKEN, skipping fetch (sample data will be used).'); process.exit(0); }

async function gql(query, variables) {
  const res = await fetch('https://api.github.com/graphql', {
    method: 'POST',
    headers: { Authorization: `bearer ${token}`, 'User-Agent': 'profile-cards' },
    body: JSON.stringify({ query, variables })
  });
  const json = await res.json();
  if (!res.ok || json.errors) throw new Error(JSON.stringify(json.errors ?? json));
  return json.data;
}

const { user } = await gql(`query($login:String!){ user(login:$login){
  followers{totalCount} pullRequests{totalCount} issues{totalCount}
  contributionsCollection{ totalCommitContributions
    contributionCalendar{ totalContributions weeks{ contributionDays{ date contributionCount contributionLevel weekday } } } }
}}`, { login: cfg.username });

const repos = [];
let after = null;
do {
  const d = await gql(`query($login:String!,$after:String){ user(login:$login){
    repositories(first:100, after:$after, ownerAffiliations:OWNER, privacy:PUBLIC){
      pageInfo{hasNextPage endCursor}
      nodes{ name url description isFork stargazerCount primaryLanguage{name color}
        repositoryTopics(first:3){nodes{topic{name}}}
        languages(first:10){edges{size node{name color}}} } } } }`, { login: cfg.username, after });
  const r = d.user.repositories;
  repos.push(...r.nodes);
  after = r.pageInfo.hasNextPage ? r.pageInfo.endCursor : null;
} while (after);

const own = repos.filter(r => !r.isFork);
const langs = {};
for (const r of own) for (const e of r.languages.edges) {
  langs[e.node.name] ??= { name: e.node.name, color: e.node.color, size: 0 };
  langs[e.node.name].size += e.size;
}
const cc = user.contributionsCollection;
await fs.mkdir(new URL('data/', dir), { recursive: true });
await fs.writeFile(new URL('data/github.json', dir), JSON.stringify({
  followers: user.followers.totalCount,
  prs: user.pullRequests.totalCount,
  issues: user.issues.totalCount,
  commits: cc.totalCommitContributions,
  stars: own.reduce((a, r) => a + r.stargazerCount, 0),
  repos: own.length,
  total: cc.contributionCalendar.totalContributions,
  weeks: cc.contributionCalendar.weeks.map(w => w.contributionDays),
  languages: Object.values(langs).sort((a, b) => b.size - a.size),
  repoList: repos.map(r => ({ name: r.name, url: r.url, description: r.description,
    language: r.primaryLanguage, topics: r.repositoryTopics.nodes.map(n => n.topic.name) }))
}, null, 1));
console.log(`Fetched ${repos.length} repos.`);
