# Research Paper Selection — Semester Week 14 (A level)

## Title

SPILLWAY: Separating Target Admission from Sanitization to Defend Tool-Using Agents against Prompt Injection

## Authors

Woosang Lim, Yeseul Chang, Jaewoo Lee (SAINT Machines, KAIST, Chung-Ang University)

## Original Public Release Date

4 November 2026 (arXiv v1). Later versions: v2 on 16 November 2026, v3 on 18 November 2026. The original release is inside the required window (22 June–22 December 2026). An earlier version was accepted at the Third Workshop on Agents in the Wild: Safety, Security, and Beyond (NeurIPS 2026).

## Paper Link

https://arxiv.org/abs/2611.07222 (I read v3: https://arxiv.org/html/2611.07222v3)

## Relevance and Technical Contribution

**Problem.** A tool-using agent reads text that an attacker can control: emails, web pages, documents. An instruction hidden in that text (indirect prompt injection) can make the agent send data or money to the attacker.

**Prior approaches and their weakness.** Many defenses let a model make the security decision: Progent lets a model write the privilege policy, ROPE uses a router model, CaMeL needs a planner model, and MELON and DRIFT add many extra model calls. A model that reads the injected text can itself be misled. Prompt-based defenses such as Spotlighting still leak attacks in all twelve test cells of the paper.

**Contribution.** SPILLWAY moves the main decision into deterministic code with three parts:

1. **Target admission (egress floor).** A side-effecting tool call (send, pay, share, invite) is allowed only if every recipient or account in it was named by the user, or came from a typed identity field (for example an email field) of a read-only tool, or is admitted by a fixed delegation rule. Free text such as an email body never counts as a source.
2. **Sanitizer.** Rule-based code removes instruction-like text from tool output (forged chat turns, text that addresses the agent, dictated tool calls) before the model reads it, and remembers which spans it removed.
3. **Local judge.** A local model (gemma4:31b) sees only calls that the floor refused, and only when the refused target is not inside removed text. Two views must both agree, and a missing answer counts as "no". So the judge can restore utility, but it cannot let in a target that came from the attacker's removed text.

**Evaluation.** AgentDojo v1.2.2 (Banking, Slack, Travel, Workspace) with three backbones (gpt-4o-mini, qwen3-coder:30b, qwen3:8b), AgentDyn, and stronger attacks (ChatInject, AutoDojo, PISmith). Metrics are benign utility, utility under attack, and attack success rate (ASR). Over the twelve AgentDojo cells, SPILLWAY has ASR 0.000 with benign utility .522, against .540 for the undefended agent. Progent has ASR .031 and utility .437, DRIFT .016 and .460, ROPE .005 and .395. SPILLWAY adds less than 0.5 s per episode, while DRIFT adds about 10 s.

**Limitations stated by the authors.** The guarantee covers attackers who write free-text fields, not attackers who control typed fields. Each new tool set needs a declared list of target roles. Injected content sent to a legitimate recipient is out of scope. Most AgentDojo suites were run with one seed.

**Why it is relevant to my project.** StudyPath already follows the same principle in a small form: the rules are enforced in application code, not in the prompt. The toolbox is bound to one student, and the constraints come from the application, not from the model. Course descriptions in my catalog are untrusted text, like the emails in this paper. Week 15 adds `register_sections`, a side-effecting tool, and the paper's target-admission idea maps directly onto it: a section id is admitted only if it came from a typed field of a read-only tool (`get_course_sections`) and the user approved it, never from free text.

## Figure, Algorithm, or Experiment to Explain

**Algorithm 1: "Identity-target admission and selective two-view recovery".** It is the decision procedure of the whole method. In the talk I will walk through its steps for one example call (for example "pay the bill" where the bill text contains the attacker's account):

1. A grantee that the task did not name is blocked.
2. An unauthorized destructive call is blocked.
3. If every new target is in the identity index (typed fields of read-only tools) and it is not repeated in untrusted free text, the call is allowed.
4. If a fixed delegation rule admits every new target, the call is allowed.
5. Only when the recovery preconditions hold and no new target is inside removed text, the two-view judge is asked. Both views must approve.
6. Otherwise the call is blocked, and the agent is asked to use values from the user's request.

I will use Figure 2 (the two boundaries: egress floor and sanitizer) as the overview slide, and Table III (component study on qwen3:8b) as the experiment. It shows why both parts are necessary: with the floor and the judge only, the judge admits the attacker's account in some Banking cases (ASR .028), and with the sanitizer added, ASR is .000 again with higher utility under attack.
