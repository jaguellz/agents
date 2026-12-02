"""Independent v5 CLI acceptance scenarios; no imports of Replay internals.

The journal can validate declared scopes and disclosures, not actual agent reading.
Real Git repositories and the public snapshot/validate CLI provide the boundary.
"""
from __future__ import annotations

import copy
import hashlib
import json
import subprocess
from pathlib import Path
import unittest

from integration import test_agents_quality as legacy


class SharedWorkspaceIntegrationTest(legacy.QualityRepositoryFixture):
    add = legacy.QualityFlowIntegrationTest.add
    validate = legacy.QualityFlowIntegrationTest.validate
    time_now = legacy.QualityFlowIntegrationTest.time_now
    record_phase = legacy.QualityFlowIntegrationTest.record_phase
    supervisor = legacy.QualityFlowIntegrationTest.supervisor
    start = legacy.QualityFlowIntegrationTest.start
    finish_action = legacy.QualityFlowIntegrationTest.finish
    change_state = legacy.QualityFlowIntegrationTest.change_state
    resume = legacy.QualityFlowIntegrationTest.resume

    def setUp(self):
        super().setUp()
        (self.repo / 'src').mkdir()
        (self.repo / 'tests').mkdir()
        (self.repo / 'src/app.py').write_text('initial\n', encoding='utf-8')
        self.run_git('add', '.')
        self.run_git('commit', '-qm', 'baseline')
        self.flow = self.repo / 'flow.md'
        self.begin()

    def begin(self, mode='cycle', version='5.0.0', lineage=None):
        self.events = []
        self.clock = 0
        self.mode, self.status, self.phase = mode, 'running', 'analysis' if mode == 'analyze' else 'implementation'
        self.version, self.lineage = version, lineage
        self.current_snapshot = {}
        self.latest = {}
        self.roles = []
        self.decision_id = None
        self.integration_id = None
        self.add('flow.created', {'flow_id': 'fixture', 'schema_version': 5,
            'protocol_version': version, 'mode': mode, 'lineage': lineage})
        self.authority()
        self.write_flow()
        self.current_snapshot = self.snapshot(self.flow)
        self.baseline = self.current_snapshot['snapshot_id']
        self.add('snapshot.captured', self.current_snapshot, refs=['e2'])
        inherited = None if lineage is None else {
            'predecessor_flow': lineage['successor_of'], 'evidence': 'preserved predecessor timing receipts',
            'spent_seconds': 4000, 'reserved_seconds': 1300,
            'reserve_reason': 'Historical unmeasured diagnostic interval; honest upper reserve'}
        self.add('budget.recorded', {'limit_seconds': 7200, 'warning_seconds': 5400,
            'accounted_through_action_seq': 0, 'inherited': inherited})

    def write_flow(self):
        legacy.QualityFlowIntegrationTest.write_flow(self)
        content = self.flow.read_text(encoding='utf-8')
        lineage = 'null' if self.lineage is None else ('\n  successor_of: ' + self.lineage['successor_of'] + '\n  applicability: ' + self.lineage['applicability'])
        content = content.replace('schema_version: 3', f'schema_version: 5\nprotocol_version: {self.version}')
        content = content.replace('lineage: null', 'lineage: ' + lineage)
        self.flow.write_text(content.replace('coop-events:v3', 'coop-events:v5'), encoding='utf-8')

    def authority(self, **extra):
        return self.add('authority.recorded', {'scope': 'fixture',
            'requested_phases': ['analysis'] if self.mode == 'analyze' else ['analysis', 'implementation', 'review'],
            'applicability': 'same scope', 'original_requirements': {'R1': 'source behaves correctly'},
            **extra}, 'operator')

    def question(self, blocking=('testing-decision',)):
        return self.add('question.recorded', {'question_id': 'question',
            'question': 'Does the requested change require integration coverage?',
            'blocking_for': list(blocking), 'evidence_refs': ['e2', 'e3']})

    def decision(self, decision='required', decision_id='decision', question=None, answer=None, checks=None, kinds=None):
        self.decision_id = decision_id
        return self.add('testing.decided', {'decision_id': decision_id, 'decision': decision,
            'reason': 'Public CLI behavior and existing integration coverage assessed',
            'evidence_refs': ['e2', 'e3'],
            'test_kinds': ([] if decision in ('none', 'pending') else ['integration']) if kinds is None else kinds,
            'checks': [{'name': 'integration', 'command': 'python3 -B -m unittest discover -s integration'}] if checks is None else checks,
            'question_id': question, 'answer_ref': answer})

    def execute(self, workspace_mode='shared'):
        # Custody contains bytes, not just Git metadata. It is outside the measured tree.
        material = Path(self.outsidedir.name) / 'baseline'
        material.mkdir(exist_ok=True)
        files = {}
        for relative in ('src/app.py', 'staged.bin', 'untracked.bin', 'mode.txt', 'deleted.txt', 'link'):
            path = self.repo / relative
            if path.is_symlink():
                files[relative] = {'symlink': str(path.readlink())}
            elif path.exists():
                data = path.read_bytes()
                (material / relative.replace('/', '_')).write_bytes(data)
                files[relative] = {'bytes': data.hex(), 'mode': path.stat().st_mode}
            else:
                files[relative] = None
        index = subprocess.run(['git', '-C', str(self.repo), 'show', ':staged.bin'], capture_output=True)
        if index.returncode == 0:
            (material / 'staged.bin.index').write_bytes(index.stdout)
            files['staged.bin.index'] = {'bytes': index.stdout.hex()}
        manifest = json.dumps(files, sort_keys=True).encode()
        (material / 'manifest.json').write_bytes(manifest)
        return self.add('execution.started', {'execution_id': 'execution',
            'baseline_snapshot': self.baseline, 'decision_id': self.decision_id,
            'workspace_mode': workspace_mode,
            'workspace_reason': 'Shared default' if workspace_mode == 'shared' else 'Separate database runtime requires an isolated checkout',
            'baseline_material': {'location': str(material.resolve()),
                                  'manifest_digest': hashlib.sha256(manifest).hexdigest()}})

    def assign(self, role, workspace_mode='shared'):
        self.roles.append(role)
        return self.add('role.assigned', {'assignment_id': f'assignment-{role}',
            'execution_id': 'execution', 'role': role, 'baseline_snapshot': self.baseline,
            'workspace': str((self.repo if workspace_mode == 'shared' else self.repo / role).resolve()),
            'write_scope': ['src'] if role == 'worker' else ['tests'],
            'baseline_read_scope': ['src', 'tests'], 'commands': [],
            'decision_id': self.decision_id, 'evidence_refs': ['e2', 'e3']})

    def submit(self, role, stage='initial', route_ref=None, handoff_id=None):
        submission_id = f'{role}-{stage}'
        data = {'submission_id': submission_id, 'execution_id': 'execution',
            'assignment_id': f'assignment-{role}', 'role': role, 'baseline_snapshot': self.baseline,
            'artifact_digest': hashlib.sha256(submission_id.encode()).hexdigest(),
            'changed_paths': ['src/app.py'] if role == 'worker' else ['tests/test_app.py'],
            'evidence_refs': ['e2', 'e3'], 'stage': stage}
        if route_ref is not None:
            data.update(route_ref=route_ref, handoff_id=handoff_id)
        self.latest[role] = submission_id
        return self.add('submission.recorded', data, role)

    def integrate(self, integration_id='integration-1'):
        # Full tree capture follows every selected submission, including late and repair work.
        self.capture()
        self.integration_id = integration_id
        return self.add('integration.recorded', {'integration_id': integration_id,
            'execution_id': 'execution', 'decision_id': self.decision_id,
            'submissions': dict(self.latest), 'snapshot_id': self.current_snapshot['snapshot_id'],
            'evidence_refs': ['e3']})

    def integrated(self, decision='required', workspace_mode='shared'):
        self.record_phase('analysis')
        self.decision(decision)
        self.execute(workspace_mode)
        for role in (('worker', 'tester') if decision == 'required' else ('worker',)):
            self.assign(role, workspace_mode)
            self.submit(role)
        self.integrate()
        self.record_phase('implementation')

    def capture(self):
        self.current_snapshot = self.snapshot(self.flow)
        return self.add('snapshot.captured', self.current_snapshot)

    def joint(self, check_id='check', exit_status=0, name='integration', command=None, drift=None):
        before = self.capture()
        started = self.time_now()
        self.clock += 1
        # A changed HEAD, index or worktree during the interval must invalidate success.
        if drift is not None:
            drift()
        finished = self.time_now()
        self.clock += 1
        after = self.capture()
        return self.add('verification.recorded', {'check_id': check_id,
            'check_name': name, 'snapshot_id': self.current_snapshot['snapshot_id'],
            'integration_id': self.integration_id,
            'command': command or 'python3 -B -m unittest discover -s integration',
            'exit_status': exit_status, 'performed_at': finished,
            'started_at': started, 'finished_at': finished,
            'before_snapshot_ref': before, 'after_snapshot_ref': after}, 'conductor', [before, after])

    def review(self, review_id='review', **extra):
        return legacy.QualityFlowIntegrationTest.review(self, review_id,
            disclosure_ids=[e['data']['disclosure_id'] for e in self.events if e['type'] == 'disclosure.recorded'], **extra)

    def finish(self, checks=('check',), **review_data):
        self.review(**review_data)
        self.record_phase('review')
        supervisor = self.supervisor()
        self.add('terminal.recorded', {'outcome': 'complete',
            'snapshot_id': self.current_snapshot['snapshot_id'], 'review_id': 'review',
            'verification_ids': list(checks), 'issue_ids': [], 'supervisor_id': supervisor})
        self.add('state.changed', {'from_status': 'running', 'to_status': 'complete',
            'from_phase': self.phase, 'to_phase': 'complete', 'reason': 'Current evidence satisfies all gates'})
        self.status = self.phase = 'complete'

    def event(self, kind, last=False):
        return next(e for e in (reversed(self.events) if last else self.events) if e['type'] == kind)

    def reject_mutations(self, cases):
        pristine = copy.deepcopy(self.events)
        for kind, field, value in cases:
            with self.subTest(kind=kind, field=field, value=value):
                self.events = copy.deepcopy(pristine)
                event = self.event(kind)
                (event if field == 'actor' else event['data'])[field] = value
                self.validate(False)
        self.events = pristine

    def failure(self, classification):
        failed = self.joint('failed', 1)
        self.add('issue.opened', {'issue_id': 'issue', 'symptom': 'Joint CLI check failed',
            'requirement_ids': ['R1'], 'evidence_refs': [failed]}, 'reviewer')
        return self.add('judgment.recorded', {'judgment_id': 'judgment',
            'integration_id': self.integration_id, 'verification_ids': ['failed'],
            'classification': classification, 'issue_id': 'issue',
            'evidence_refs': [failed, 'e2', 'e3'],
            'rationale': 'Compared original requirements and observable failure'}, 'judge')

    def route(self, route, owner):
        return self.add('route.recorded', {'gap_id': 'issue', 'route': route,
            'owner': owner, 'reason': 'Repair independently diagnosed responsibility',
            'judgment_id': 'judgment'})

    def handoff(self, role, route, disclosures=()):
        return self.add('handoff.recorded', {'handoff_id': f'handoff-{role}',
            'execution_id': 'execution', 'recipient': role, 'source_refs': [route],
            'summary': 'Scenario: CLI rejects a valid input; expected acceptance, actual rejection. Fix the scoped contract violation.',
            'disclosure_refs': list(disclosures)})

    def test_shared_and_justified_isolated_complete_real_cli(self):
        for mode in ('shared', 'isolated'):
            with self.subTest(mode=mode):
                self.begin()
                self.integrated(workspace_mode=mode)
                self.joint()
                self.finish()
                result = self.validate(live=True)
                self.assertEqual(result['protocol_version'], '5.0.0')
                self.assertEqual(result['testing_decision'], 'required')
                self.assertEqual(set(result['assigned_roles']), {'worker', 'tester'})
                self.assertEqual(result['disclosures'], [])
                self.reject_mutations([('execution.started', 'workspace_reason', ''),
                    ('execution.started', 'actor', 'worker')])
                if mode == 'isolated':
                    self.reject_mutations([('role.assigned', 'workspace', str((self.repo / 'tester').resolve())),
                        ('role.assigned', 'workspace', str((self.repo / 'tester' / 'nested').resolve()))])

    def test_none_needs_only_worker_but_still_checks_review_supervisor(self):
        self.integrated('none')
        self.joint()
        self.finish()
        result = self.validate(live=True)
        self.assertEqual(result['testing_decision'], 'none')
        self.assertEqual(result['assigned_roles'], ['worker'])
        self.reject_mutations([('testing.decided', 'test_kinds', ['integration']),
            ('terminal.recorded', 'verification_ids', []),
            ('terminal.recorded', 'supervisor_id', None)])
        self.begin()
        self.integrated('none')
        self.assign('tester')
        self.validate(False)

    def test_late_tester_uses_original_baseline_and_new_latest_decision(self):
        self.integrated('none')
        self.joint('old-pass')
        self.decision('required', 'late-decision')
        self.assign('tester')
        self.submit('tester')
        self.integrate('integration-2')
        self.record_phase('implementation')
        self.joint('fresh')
        self.finish(('fresh',))
        self.validate(live=True)
        self.reject_mutations([('terminal.recorded', 'verification_ids', ['old-pass'])])
        self.begin()
        self.integrated()
        self.decision('none', 'withdraw-tester')
        self.validate(False)

    def test_pending_allows_analysis_but_not_work_and_needs_real_answer(self):
        self.question()
        self.decision('pending', question='question')
        self.record_phase('analysis')
        self.assertEqual(self.validate()['testing_decision'], 'pending')
        self.reject_mutations([('question.recorded', 'actor', 'worker'),
            ('question.recorded', 'blocking_for', []),
            ('question.recorded', 'blocking_for', ['everything'])])
        pristine = copy.deepcopy(self.events)
        for operation in (self.execute, lambda: self.assign('worker'), lambda: self.submit('worker'), self.integrate, self.joint):
            with self.subTest(operation=operation):
                self.events = copy.deepcopy(pristine)
                operation()
                self.validate(False)
        self.events = copy.deepcopy(pristine)
        answer = self.authority(answers_question_id='question', operator_decision='Integration tests are required')
        self.events[-1]['refs'] = [self.event('question.recorded')['id']]
        self.decision('required', 'resolved', 'question', answer)
        self.execute()
        for role in ('worker', 'tester'):
            self.assign(role)
            self.submit(role)
        self.integrate()
        self.record_phase('implementation')
        self.joint()
        self.finish()
        self.validate()
        # Removing the actual operator decision cannot turn elapsed time into consent.
        self.event('authority.recorded', last=True)['data']['operator_decision'] = ''
        self.validate(False)
        self.events = copy.deepcopy(pristine)
        self.decision('required', 'unanswered', 'question', None)
        self.validate(False)

    def test_decisions_require_conductor_evidence_exact_checks_and_unit_authority(self):
        self.integrated()
        self.validate()
        self.reject_mutations([('testing.decided', 'actor', 'analyst'),
            ('testing.decided', 'actor', 'tester'), ('testing.decided', 'evidence_refs', []),
            ('testing.decided', 'checks', []), ('testing.decided', 'test_kinds', []),
            ('testing.decided', 'test_kinds', ['unit']),
            ('testing.decided', 'checks', [{'name': 'x', 'command': 'a'}, {'name': 'x', 'command': 'b'}])])
        self.begin()
        unit_authority = self.authority(operator_decision='Explicitly authorize new unit tests for this flow', authorized_test_kinds=['unit'])
        self.record_phase('analysis')
        self.decision(kinds=['unit'], answer=unit_authority)
        self.execute()
        self.assign('worker')
        self.assign('tester')
        self.validate()
        approved = copy.deepcopy(self.events)
        for grant, text in (([], 'Do not authorize unit tests'), (['integration'], 'Authorize integration tests only')):
            with self.subTest(grant=grant):
                self.events = copy.deepcopy(approved)
                authority = self.event('authority.recorded', last=True)
                authority['data'].update(authorized_test_kinds=grant, operator_decision=text)
                self.validate(False)

    def test_assignments_reject_overlap_traversal_flow_and_scope_escapes(self):
        self.integrated()
        self.validate()
        self.reject_mutations([('role.assigned', 'workspace', 'relative'),
            ('role.assigned', 'baseline_snapshot', '0' * 64),
            ('role.assigned', 'write_scope', []), ('role.assigned', 'write_scope', ['tests/sub']),
            ('role.assigned', 'write_scope', ['../escape']), ('role.assigned', 'write_scope', ['/absolute']),
            ('role.assigned', 'write_scope', ['src/./nested']), ('role.assigned', 'write_scope', ['src\\nested']),
            ('role.assigned', 'write_scope', ['src/*']), ('role.assigned', 'write_scope', ['.agent-coop']), ('role.assigned', 'write_scope', ['flow.md']),
            ('role.assigned', 'baseline_read_scope', ['../other']),
            ('role.assigned', 'actor', 'worker')])
        self.begin()
        self.record_phase('analysis')
        self.decision()
        self.execute()
        (self.repo / 'alias').symlink_to(self.repo / 'src', target_is_directory=True)
        self.assign('worker')
        self.assign('tester')
        self.events[-1]['data']['write_scope'] = ['alias/sub']
        self.validate(False)
        self.events[-1]['data']['write_scope'] = ['tests']
        self.validate()
        (self.repo / 'outside').symlink_to(Path(self.outsidedir.name), target_is_directory=True)
        self.events[-1]['data']['write_scope'] = ['outside/nested']
        self.validate(False)
        # Compare real file aliases: an ordinary scoped test file is safe,
        # while another flow's protected history remains forbidden by alias.
        safe_target = self.repo / 'tests/control.py'
        safe_target.write_text('safe fixture\n', encoding='utf-8')
        history_target = self.repo / '.agent-coop/other-flow/history.md'
        history_target.parent.mkdir(parents=True)
        history_target.write_text('protected historical flow\n', encoding='utf-8')
        (self.repo / 'safe-file-alias').symlink_to(safe_target)
        (self.repo / 'history-file-alias').symlink_to(history_target)
        self.events[-1]['data']['write_scope'] = ['safe-file-alias']
        self.validate()
        self.events[-1]['data']['write_scope'] = ['history-file-alias']
        self.validate(False)
        self.events[-1]['data']['write_scope'] = ['safe-file-alias']
        self.validate()

    def test_dirty_baseline_snapshot_and_custody_preserve_original_states(self):
        (self.repo / 'staged.bin').write_bytes(b'original\x00')
        (self.repo / 'deleted.txt').write_text('delete me', encoding='utf-8')
        (self.repo / 'mode.txt').write_text('executable', encoding='utf-8')
        self.run_git('add', '.')
        self.run_git('commit', '-qm', 'dirty baseline setup')
        (self.repo / 'staged.bin').write_bytes(b'staged\x00\xff')
        self.run_git('add', 'staged.bin')
        (self.repo / 'staged.bin').write_bytes(b'worktree\x80')
        (self.repo / 'deleted.txt').unlink()
        (self.repo / 'mode.txt').chmod(0o755)
        (self.repo / 'untracked.bin').write_bytes(b'untracked\x00')
        (self.repo / 'link').symlink_to('src/app.py')
        self.begin()
        original = copy.deepcopy(self.current_snapshot)
        self.integrated()
        self.joint()
        self.finish()
        self.validate(live=True)
        entries = self.entries(original)
        self.assertNotEqual(entries['staged.bin']['index']['digest'], entries['staged.bin']['worktree']['digest'])
        self.assertIsNone(entries['deleted.txt']['worktree'])
        self.assertEqual(entries['mode.txt']['worktree']['mode'], '100755')
        self.assertEqual(entries['link']['worktree']['kind'], 'symlink')
        material = self.event('execution.started')['data']['baseline_material']
        manifest = Path(material['location']) / 'manifest.json'
        self.assertEqual(hashlib.sha256(manifest.read_bytes()).hexdigest(), material['manifest_digest'])
        self.assertEqual((manifest.parent / 'staged.bin').read_bytes(), b'worktree\x80')
        self.assertEqual((manifest.parent / 'staged.bin.index').read_bytes(), b'staged\x00\xff')
        self.reject_mutations([('execution.started', 'baseline_material', {'location': 'relative', 'manifest_digest': 'a' * 64}),
            ('execution.started', 'baseline_material', {'location': material['location'], 'manifest_digest': 'INVALID'})])

    def test_submissions_and_integration_bind_assigned_role_and_latest_artifacts(self):
        self.integrated()
        self.validate()
        self.reject_mutations([('submission.recorded', 'actor', 'tester'),
            ('submission.recorded', 'assignment_id', 'assignment-tester'),
            ('submission.recorded', 'execution_id', 'invented'),
            ('submission.recorded', 'baseline_snapshot', '0' * 64),
            ('submission.recorded', 'artifact_digest', 'A' * 64),
            ('submission.recorded', 'submission_id', 'e3'),
            ('submission.recorded', 'changed_paths', ['tests/test_app.py']),
            ('submission.recorded', 'changed_paths', ['src-other/app.py']),
            ('submission.recorded', 'changed_paths', ['src/../tests/test_app.py']),
            ('integration.recorded', 'submissions', {'worker': 'worker-initial'}),
            ('integration.recorded', 'actor', 'worker'),
            ('integration.recorded', 'decision_id', 'invented')])
        self.submit('worker')
        self.events[-1]['data']['submission_id'] = 'duplicate-initial'
        self.validate(False)
        # A normal prefix assignment must check the submitted descendant's
        # resolved target, not merely the lexical src/ prefix.
        history = self.repo / '.agent-coop/other-flow/history.md'
        history.parent.mkdir(parents=True)
        history.write_text('protected history\n', encoding='utf-8')
        sibling = self.repo / 'tests/test_app.py'
        sibling.write_text('tester-owned fixture\n', encoding='utf-8')
        own = self.repo / 'src/real.py'
        own.write_text('worker-owned fixture\n', encoding='utf-8')
        alias = self.repo / 'src/alias.py'
        for target, accepted in ((own, True), (history, False), (sibling, False)):
            with self.subTest(submitted_target=str(target.relative_to(self.repo))):
                if alias.is_symlink():
                    alias.unlink()
                alias.symlink_to(target)
                self.begin()
                self.record_phase('analysis')
                self.decision()
                self.execute()
                self.assign('worker')
                self.assign('tester')
                self.submit('worker')
                self.events[-1]['data']['changed_paths'] = ['src/alias.py']
                self.validate(accepted)

    def test_check_interval_actor_command_and_terminal_selection(self):
        self.integrated()
        self.joint()
        self.finish()
        self.validate()
        self.reject_mutations([('verification.recorded', 'actor', 'worker'),
            ('verification.recorded', 'check_name', 'unknown'),
            ('verification.recorded', 'command', 'python3 -m different'),
            ('verification.recorded', 'before_snapshot_ref', 'e2'),
            ('verification.recorded', 'after_snapshot_ref', 'e3'),
            ('verification.recorded', 'started_at', '2025-01-01T00:00:00Z'),
            ('verification.recorded', 'finished_at', '2027-01-01T00:00:00Z'),
            ('verification.recorded', 'performed_at', '2025-01-01T00:00:00Z'),
            ('terminal.recorded', 'verification_ids', [])])

    def test_changed_check_plan_requires_all_current_commands(self):
        self.integrated()
        self.joint('old')
        self.decision('required', 'decision-two', checks=[
            {'name': 'integration', 'command': 'python3 -B -m unittest discover -s integration'},
            {'name': 'contracts', 'command': 'python3 -B -m unittest discover -s coop'}])
        self.integrate('integration-2')
        self.record_phase('implementation')
        self.joint('fresh-integration')
        self.joint('fresh-contracts', name='contracts', command='python3 -B -m unittest discover -s coop')
        self.finish(('fresh-integration', 'fresh-contracts'))
        self.validate()
        self.reject_mutations([('terminal.recorded', 'verification_ids', ['old', 'fresh-contracts']),
            ('terminal.recorded', 'verification_ids', ['fresh-integration'])])

    def test_open_review_finding_routes_to_owner_and_blocks_completion_until_fixed(self):
        self.integrated()
        evidence = self.joint()
        self.add('issue.opened', {'issue_id': 'issue',
            'symptom': 'Reviewer identified an unmet observable R1 behavior',
            'requirement_ids': ['R1'], 'evidence_refs': [evidence]}, 'reviewer')
        self.review('actionable-review', verdict='non-conformant',
            finding_ids=['issue'], gap_ids=['issue'],
            acceptance_matrix={'R1': {'plan': 'pass', 'code': 'fail', 'evidence': 'fail'}})
        route = self.add('route.recorded', {'gap_id': 'issue',
            'route': 'implementation-fix', 'owner': 'worker',
            'reason': 'Implement missing observable R1 behavior and verify it',
            'review_id': 'actionable-review'})
        self.validate()
        supervisor = self.supervisor(issues=['issue'])
        self.add('terminal.recorded', {'outcome': 'complete',
            'snapshot_id': self.current_snapshot['snapshot_id'],
            'review_id': 'actionable-review', 'verification_ids': ['check'],
            'issue_ids': ['issue'], 'supervisor_id': supervisor})
        self.validate(False)
        self.events.pop()
        self.handoff('worker', route)
        self.submit('worker', 'repair', route, 'handoff-worker')
        self.integrate('integration-2')
        self.record_phase('implementation')
        evidence = self.joint('fixed-check')
        disposition = {'issue': {'state': 'fixed',
            'rationale': 'Fresh evidence confirms the originally missing R1 behavior',
            'evidence_refs': [evidence]}}
        review = self.review('fixed-review', issue_dispositions=disposition)
        self.add('issue.updated', {'issue_id': 'issue', 'state': 'fixed',
            'evidence_refs': [review]})
        self.finish(('fixed-check',), issue_dispositions=disposition)
        # Both passing reviews contradict the earlier non-conformant review on
        # this unchanged snapshot; acknowledge their exact event IDs.
        final_review = self.event('review.recorded', last=True)['id']
        supervisor = self.event('supervisor.recorded', last=True)
        supervisor['data']['trigger_refs'] = [review, final_review]
        supervisor['data']['issue_refs'] = ['issue']
        self.validate(live=True)

    def test_same_snapshot_new_checks_and_reintegration_require_fresh_review(self):
        self.integrated()
        self.joint('old-check')
        self.review('early-review')
        original_snapshot = self.current_snapshot['snapshot_id']
        self.decision('required', 'expanded-checks', checks=[
            {'name': 'integration', 'command': 'python3 -B -m unittest discover -s integration'},
            {'name': 'contracts', 'command': 'python3 -B -m unittest discover -s coop'}])
        self.integrate('integration-2')
        self.assertEqual(self.current_snapshot['snapshot_id'], original_snapshot)
        self.record_phase('implementation')
        self.joint('new-integration')
        self.joint('new-contracts', name='contracts',
            command='python3 -B -m unittest discover -s coop')
        self.record_phase('review')
        supervisor = self.supervisor()
        self.add('terminal.recorded', {'outcome': 'complete',
            'snapshot_id': original_snapshot, 'review_id': 'early-review',
            'verification_ids': ['new-integration', 'new-contracts'],
            'issue_ids': [], 'supervisor_id': supervisor})
        self.validate(False)
        self.events.pop()
        self.finish(('new-integration', 'new-contracts'))
        self.validate(live=True)

    def test_equivalent_honest_check_intervals_do_not_create_progress(self):
        self.integrated()
        self.add('issue.opened', {'issue_id': 'issue',
            'symptom': 'Diagnostic question about observable service behavior',
            'requirement_ids': ['R1'], 'evidence_refs': ['e3']}, 'reviewer')
        checks = []
        attempts = []
        for number in (1, 2):
            evidence = self.joint(f'diagnostic-{number}')
            check = copy.deepcopy(self.events[-1]['data'])
            checks.append(check)
            attempt = self.add('attempt.recorded', {
                'attempt_id': f'attempt-{number}', 'issue_refs': ['issue'],
                'hypothesis': 'The current integration passes the required CLI check',
                'action': 'Observe the required check on the unchanged integration',
                'input_snapshot': self.current_snapshot['snapshot_id'],
                'output_snapshot': self.current_snapshot['snapshot_id'],
                'evidence_refs': [evidence],
                'progress_delta': {'new_evidence_event_ids': [evidence],
                    'resolved_requirement_ids': [], 'new_cause_ids': []}})
            attempts.append(attempt)
            pending = self.validate()['next_required']
            required = {'type': 'supervisor.recorded', 'trigger_refs': [attempt]}
            if number == 1:
                self.assertNotIn(required, pending)
            else:
                self.assertIn(required, pending)
        for field in ('snapshot_id', 'integration_id', 'command', 'exit_status', 'check_name'):
            self.assertEqual(checks[0][field], checks[1][field])
        for field in ('started_at', 'finished_at', 'before_snapshot_ref', 'after_snapshot_ref'):
            self.assertNotEqual(checks[0][field], checks[1][field])
        self.start()
        self.validate(False)
        self.events.pop()
        self.supervisor([attempts[-1]], ['issue'])
        self.start()
        self.validate()

    def test_real_git_head_index_and_worktree_drift_reject_exit_zero(self):
        def head_drift():
            self.run_git('commit', '--allow-empty', '-qm', 'external HEAD movement')
        def index_drift():
            (self.repo / 'unrelated').write_text('external index change', encoding='utf-8')
            self.run_git('add', 'unrelated')
        def worktree_drift():
            (self.repo / 'src/app.py').write_text('external worktree edit', encoding='utf-8')
        for drift in (head_drift, index_drift, worktree_drift):
            with self.subTest(drift=drift.__name__):
                self.begin()
                self.integrated()
                self.joint(drift=drift)
                self.validate(False, live=True)

    def test_same_digest_recapture_does_not_erase_honest_success_time(self):
        self.integrated()
        self.joint()
        self.capture()
        self.finish()
        self.validate(live=True)

    def test_all_judge_classifications_keep_routes_and_actor_checks(self):
        cases = {'implementation': [('implementation-fix', 'worker')],
            'test': [('test-fix', 'tester')],
            'both': [('implementation-fix', 'worker'), ('test-fix', 'tester')],
            'environment': [('evidence-collection', 'scraper')],
            'insufficient-evidence': [('evidence-collection', 'worker')],
            'ambiguous': [('operator', 'operator')]}
        for classification, routes in cases.items():
            with self.subTest(classification=classification):
                self.begin()
                self.integrated()
                self.failure(classification)
                for kind, owner in routes:
                    self.route(kind, owner)
                self.validate()
                self.reject_mutations([('judgment.recorded', 'actor', 'worker'),
                    ('route.recorded', 'owner', 'judge'),
                    ('judgment.recorded', 'verification_ids', ['missing'])])

    def test_sanitized_repair_handoff_and_source_role_disclosure(self):
        self.integrated()
        self.failure('implementation')
        route = self.route('implementation-fix', 'worker')
        self.add('disclosure.recorded', {'disclosure_id': 'disclosure', 'execution_id': 'execution',
            'recipient': 'worker', 'source_role': 'tester', 'paths': ['tests/test_app.py'],
            'content_digest': hashlib.sha256(b'bounded disclosed fragment').hexdigest(),
            'reason': 'Exact assertion fragment needed to resolve the scoped interface ambiguity'})
        self.handoff('worker', route, ['disclosure'])
        self.submit('worker', 'repair', route, 'handoff-worker')
        self.integrate('integration-2')
        self.record_phase('implementation')
        evidence = self.joint('fresh')
        review = self.review(issue_dispositions={'issue': {'state': 'fixed',
            'rationale': 'Current CLI evidence confirms the original requirement', 'evidence_refs': [evidence]}})
        self.add('issue.updated', {'issue_id': 'issue', 'state': 'fixed', 'evidence_refs': [review]})
        result = self.validate()
        self.assertEqual(result['disclosures'], ['disclosure'])
        self.reject_mutations([('disclosure.recorded', 'source_role', 'worker'),
            ('disclosure.recorded', 'paths', ['src/app.py']),
            ('disclosure.recorded', 'content_digest', 'bad'),
            ('disclosure.recorded', 'execution_id', 'invented'),
            ('disclosure.recorded', 'reason', ''),
            ('handoff.recorded', 'recipient', 'tester'),
            ('handoff.recorded', 'source_refs', ['e2']),
            ('handoff.recorded', 'summary', ''),
            ('review.recorded', 'disclosure_ids', [])])
        repair = next(e for e in self.events if e['type'] == 'submission.recorded' and e['data']['stage'] == 'repair')
        repair['data'].pop('handoff_id')
        self.validate(False)

    def test_repair_without_disclosure_stays_sanitized_and_requires_owner_route(self):
        for role, classification, route_kind in [('worker', 'implementation', 'implementation-fix'), ('tester', 'test', 'test-fix')]:
            with self.subTest(role=role):
                self.begin()
                self.integrated()
                self.failure(classification)
                route = self.route(route_kind, role)
                self.handoff(role, route)
                self.submit(role, 'repair', route, f'handoff-{role}')
                self.integrate('integration-2')
                self.record_phase('implementation')
                self.joint('fresh')
                self.validate()
                self.event('integration.recorded', last=True)['data']['submissions'][role] = f'{role}-initial'
                self.validate(False)

    def test_environment_recovery_cannot_republish_pass_from_before_evidence(self):
        for classification in ('environment', 'insufficient-evidence'):
            with self.subTest(classification=classification):
                self.begin()
                self.integrated()
                self.joint('old-pass')
                old_time = self.event('verification.recorded', last=True)['data']['started_at']
                self.failure(classification)
                self.route('evidence-collection', 'scraper')
                pristine = copy.deepcopy(self.events)
                self.joint('premature')
                self.validate(False)
                self.events = pristine
                self.add('cause.recorded', {'cause_id': 'diagnostic-evidence',
                    'summary': 'Required runtime inputs restored and observed', 'confidence': 'confirmed',
                    'evidence_refs': ['e2', 'e3']}, 'scraper')
                self.joint('fresh')
                self.validate()
                self.event('verification.recorded', last=True)['data']['started_at'] = old_time
                self.validate(False)

    def test_closed_historical_issue_needs_current_review_disposition(self):
        self.integrated()
        self.failure('implementation')
        route = self.route('implementation-fix', 'worker')
        self.handoff('worker', route)
        self.submit('worker', 'repair', route, 'handoff-worker')
        self.integrate('integration-2')
        self.record_phase('implementation')
        evidence = self.joint('fresh')
        disposition = {'issue': {'state': 'fixed', 'rationale': 'Verified with fresh integration evidence', 'evidence_refs': [evidence]}}
        review = self.review('repair-review', issue_dispositions=disposition)
        self.add('issue.updated', {'issue_id': 'issue', 'state': 'fixed', 'evidence_refs': [review]})
        self.capture()
        self.finish(('fresh',), issue_dispositions=disposition)
        self.validate()
        self.event('review.recorded', last=True)['data']['issue_dispositions'] = {}
        self.validate(False)

    def test_versions_extensions_unknown_events_and_v4_pair_rejection(self):
        self.begin('analyze')
        legacy.QualityFlowIntegrationTest.complete(self)
        self.assertIsNone(self.validate(live=True)['testing_decision'])
        for version in ('5.0.0', '5.2.19', '5.100.0'):
            with self.subTest(version=version):
                self.begin(version=version)
                self.integrated()
                self.joint()
                self.finish()
                self.event('testing.decided')['data']['extensions'] = {'future_annotation': {'enabled': True}}
                self.assertEqual(self.validate()['protocol_version'], version)
        for version in ('4.0.0', '6.0.0', '05.0.0', '5.01.0', '5.0', 'v5.0.0', '5.0.0-rc1'):
            with self.subTest(version=version):
                self.begin(version=version)
                self.validate(False)
        self.begin()
        self.event('flow.created')['data']['protocol_version'] = '5.1.0'
        self.validate(False)
        self.begin()
        self.add('future.unknown', {'extensions': {'non_gating': True}})
        self.validate(False)
        self.begin()
        self.add('pair.started', {'pair_id': 'legacy-pair'})
        self.validate(False)
        self.begin()
        self.record_phase('analysis')
        self.decision('pending', question=None)
        self.events[-1]['data']['extensions'] = {'operator_approved': True}
        self.validate(False)

    def test_scoped_override_keeps_original_requirements_and_actual_authority(self):
        question = self.question(('override',))
        authority = self.authority(answers_question_id='question', operator_decision='Permit the bounded R1 replacement in this flow')
        self.events[-1]['refs'] = [question]
        self.add('override.recorded', {'override_id': 'override', 'requirement_ids': ['R1'],
            'authority_ref': authority, 'scope': 'fixture only',
            'replacement': 'Source behavior follows the operator approved interface',
            'reason': 'Explicit same-flow requirement exception'})
        self.validate()
        self.reject_mutations([('override.recorded', 'requirement_ids', ['invented']),
            ('override.recorded', 'authority_ref', 'e2'),
            ('override.recorded', 'scope', ''), ('override.recorded', 'actor', 'worker')])
        self.event('authority.recorded', last=True)['data']['original_requirements']['R1'] = 'rewritten original'
        self.validate(False)

    def test_cumulative_budget_and_resume_cannot_reset_inherited_usage(self):
        self.begin(lineage={'successor_of': 'predecessor-flow', 'applicability': 'same bounded task'})
        self.assertEqual(self.validate()['usage_seconds'], 5300)
        self.integrated()
        self.start()
        finish = self.finish_action(100)
        result = self.validate()
        self.assertEqual(result['usage_seconds'], 5400)
        self.assertIn({'type': 'supervisor.recorded', 'trigger_refs': [finish]}, result['next_required'])
        self.supervisor([finish])
        self.change_state('awaiting-input')
        authority = self.authority(operator_decision='Resume the same bounded task')
        self.resume('awaiting-input', 1, authority)
        self.assertEqual(self.validate()['usage_seconds'], 5400)
        self.reject_mutations([('budget.recorded', 'inherited', None),
            ('budget.recorded', 'inherited', {'predecessor_flow': 'other', 'evidence': 'receipt', 'spent_seconds': 0,
                'reserved_seconds': 0, 'reserve_reason': ''})])
        valid = copy.deepcopy(self.events)
        self.event('action.finished')['at'] = '2026-01-01T00:00:00Z'
        self.validate(False)
        self.events = valid
        self.start(2)
        exhausted = self.finish_action(1800, 2)
        self.assertEqual(self.validate()['usage_seconds'], 7200)
        self.supervisor([exhausted])
        self.start(3)
        self.validate(False)


if __name__ == '__main__':
    unittest.main()
