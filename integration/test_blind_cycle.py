from __future__ import annotations

import copy
import hashlib
import unittest

from integration import test_agents_quality as legacy


class BlindCycleIntegrationTest(legacy.QualityRepositoryFixture):
    add = legacy.QualityFlowIntegrationTest.add
    snapshot = legacy.QualityRepositoryFixture.snapshot
    validate = legacy.QualityFlowIntegrationTest.validate
    time_now = legacy.QualityFlowIntegrationTest.time_now
    record_phase = legacy.QualityFlowIntegrationTest.record_phase
    review = legacy.QualityFlowIntegrationTest.review
    supervisor = legacy.QualityFlowIntegrationTest.supervisor

    def setUp(self):
        super().setUp()
        (self.repo / 'source.txt').write_text('initial\n', encoding='utf-8')
        self.run_git('add', 'source.txt')
        self.run_git('commit', '-qm', 'fixture')
        self.flow = self.repo / 'flow.md'
        self.begin()

    def begin(self, mode='cycle'):
        legacy.QualityFlowIntegrationTest.begin(self, mode)
        self.events[0]['data']['schema_version'] = 4
        self.baseline = self.current_snapshot['snapshot_id']
        self.integration_id = 'integration-1'

    def write_flow(self):
        legacy.QualityFlowIntegrationTest.write_flow(self)
        content = self.flow.read_text(encoding='utf-8')
        self.flow.write_text(content.replace('schema_version: 3', 'schema_version: 4')
                             .replace('coop-events:v3', 'coop-events:v4'), encoding='utf-8')

    def pair(self):
        self.record_phase('analysis')
        return self.add('pair.started', {
            'pair_id': 'pair', 'baseline_snapshot': self.baseline,
            'worker_workspace': str(self.repo / 'worker'),
            'tester_workspace': str(self.repo / 'tester'),
            'worker_scope': ['src'], 'tester_scope': ['tests'],
            'test_required': True, 'test_reason': 'Changed behavior requires CLI integration coverage',
        })

    def submit(self, role, stage='initial', route_ref=None):
        submission_id = f'{role}-{stage}'
        data = {'submission_id': submission_id, 'pair_id': 'pair', 'role': role,
                'baseline_snapshot': self.baseline,
                'artifact_digest': hashlib.sha256(submission_id.encode()).hexdigest(),
                'changed_paths': ['src/app.py'] if role == 'worker' else ['tests/test_app.py'],
                'evidence_refs': ['e2', 'e3'], 'stage': stage}
        if route_ref is not None:
            data['route_ref'] = route_ref
        return self.add('submission.recorded', data, role)

    def integrate(self, worker='worker-initial', tester='tester-initial', integration_id='integration-1'):
        self.integration_id = integration_id
        return self.add('integration.recorded', {
            'integration_id': integration_id, 'pair_id': 'pair',
            'worker_submission': worker, 'tester_submission': tester,
            'snapshot_id': self.current_snapshot['snapshot_id'], 'evidence_refs': ['e3'],
        })

    def joint(self, check_id='check', exit_status=0):
        return self.add('verification.recorded', {
            'check_id': check_id, 'snapshot_id': self.current_snapshot['snapshot_id'],
            'integration_id': self.integration_id, 'command': 'python3 -m unittest',
            'exit_status': exit_status, 'performed_at': self.time_now(),
        }, 'worker', ['e3'])

    def integrated(self):
        self.pair()
        self.submit('worker')
        self.submit('tester')
        self.integrate()
        self.record_phase('implementation')

    def finish(self, check_id='check'):
        self.review()
        self.record_phase('review')
        supervisor_id = self.supervisor()
        self.add('terminal.recorded', {
            'outcome': 'complete', 'snapshot_id': self.current_snapshot['snapshot_id'],
            'review_id': 'review', 'verification_ids': [check_id],
            'issue_ids': [], 'supervisor_id': supervisor_id,
        })
        self.add('state.changed', {'from_status': 'running', 'to_status': 'complete',
            'from_phase': self.phase, 'to_phase': 'complete', 'reason': 'All acceptance checks passed'})
        self.status = self.phase = 'complete'

    def failure(self, classification):
        failed = self.joint('failed', 1)
        self.add('issue.opened', {'issue_id': 'issue', 'symptom': 'Joint check failed',
            'requirement_ids': ['R1'], 'evidence_refs': [failed]}, 'reviewer')
        return self.add('judgment.recorded', {'judgment_id': 'judgment',
            'integration_id': self.integration_id, 'verification_ids': ['failed'],
            'classification': classification, 'issue_id': 'issue',
            'evidence_refs': [failed, 'e2', 'e3'],
            'rationale': 'Compared failing check, source, tests and requested behavior'}, 'judge')

    def route(self, route, owner):
        return self.add('route.recorded', {'gap_id': 'issue', 'route': route,
            'owner': owner, 'reason': 'Follow independently diagnosed responsibility',
            'judgment_id': 'judgment'})

    def test_complete_v4_cycle_and_analysis_only(self):
        self.integrated()
        self.joint()
        self.finish()
        self.validate(live=True)
        self.begin('analyze')
        legacy.QualityFlowIntegrationTest.complete(self)
        self.validate(live=True)

    def test_pair_ownership_and_workspace_independence(self):
        self.integrated()
        self.joint()
        self.finish()
        self.validate()
        pristine = copy.deepcopy(self.events)
        defects = [
            ('worker_workspace', str(self.repo / 'tester')),
            ('tester_workspace', str(self.repo / 'worker' / 'nested')),
            ('worker_workspace', 'relative-workspace'),
            ('tester_scope', ['src/subdir']), ('worker_scope', []),
            ('worker_scope', ['../src']), ('worker_scope', ['/src']),
            ('worker_scope', ['src\\nested']), ('worker_scope', ['src/./nested']),
            ('baseline_snapshot', '0' * 64),
        ]
        for field, value in defects:
            with self.subTest(field=field, value=value):
                self.events = copy.deepcopy(pristine)
                next(e['data'] for e in self.events if e['type'] == 'pair.started')[field] = value
                self.validate(False)

    def test_submission_identity_scope_and_baseline(self):
        self.integrated()
        self.validate()
        pristine = copy.deepcopy(self.events)
        for field, value in [('role', 'tester'), ('baseline_snapshot', '0' * 64),
                             ('changed_paths', ['tests/test_app.py']),
                             ('changed_paths', ['src-other/app.py']),
                             ('changed_paths', ['src/../tests/a.py']),
                             ('artifact_digest', 'not-a-digest'), ('stage', 'repair')]:
            with self.subTest(field=field, value=value):
                self.events = copy.deepcopy(pristine)
                next(e['data'] for e in self.events if e['type'] == 'submission.recorded')[field] = value
                self.validate(False)

    def test_both_initial_submissions_required_before_integration(self):
        self.integrated()
        self.validate()
        pristine = copy.deepcopy(self.events)
        for role in ('worker', 'tester'):
            with self.subTest(role=role):
                self.events = [e for e in copy.deepcopy(pristine)
                               if not (e['type'] == 'submission.recorded' and e['actor'] == role)]
                self.validate(False)
        self.events = copy.deepcopy(pristine)
        self.events = [e for e in self.events if e['type'] != 'pair.started']
        self.validate(False)

    def test_duplicate_initial_submission_is_rejected(self):
        self.pair()
        self.submit('worker')
        self.submit('tester')
        self.validate()
        self.submit('worker')
        self.events[-1]['data']['submission_id'] = 'worker-second-initial'
        self.validate(False)

    def test_joint_check_and_integration_must_be_current(self):
        self.integrated()
        self.joint()
        self.finish()
        self.validate()
        pristine = copy.deepcopy(self.events)
        for kind, field, value in [
            ('verification.recorded', 'integration_id', 'missing'),
            ('verification.recorded', 'snapshot_id', '0' * 64),
            ('integration.recorded', 'snapshot_id', '0' * 64),
            ('integration.recorded', 'tester_submission', 'missing'),
        ]:
            with self.subTest(kind=kind, field=field):
                self.events = copy.deepcopy(pristine)
                next(e['data'] for e in self.events if e['type'] == kind)[field] = value
                self.validate(False)

    def test_completed_cycle_requires_joint_check(self):
        self.integrated()
        self.joint()
        self.finish()
        self.validate()
        self.events = [e for e in self.events if e['type'] != 'verification.recorded']
        next(e['data'] for e in self.events if e['type'] == 'terminal.recorded')['verification_ids'] = []
        self.validate(False)

    def test_undiagnosed_failure_blocks_review_repair_and_integration(self):
        self.integrated()
        self.joint()
        self.validate()
        self.joint('failed', 1)
        pristine = copy.deepcopy(self.events)
        for action in ('review', 'repair', 'integrate'):
            with self.subTest(action=action):
                self.events = copy.deepcopy(pristine)
                if action == 'review':
                    self.review()
                elif action == 'repair':
                    self.submit('worker', 'repair')
                else:
                    self.integrate(integration_id='integration-2')
                self.validate(False)

    def test_judge_classifications_and_required_routes(self):
        classifications = {
            'implementation': [('implementation-fix', 'worker')],
            'test': [('test-fix', 'tester')],
            'both': [('implementation-fix', 'worker'), ('test-fix', 'tester')],
            'environment': [('evidence-collection', 'scraper')],
            'insufficient-evidence': [('evidence-collection', 'worker')],
            'ambiguous': [('operator', 'operator')],
        }
        for classification, routes in classifications.items():
            with self.subTest(classification=classification):
                self.begin()
                self.integrated()
                self.failure(classification)
                for route, owner in routes:
                    self.route(route, owner)
                self.validate()
                pristine = copy.deepcopy(self.events)
                self.events[-1]['data']['owner'] = 'judge'
                self.validate(False)
                self.events = pristine
                self.events = [e for e in self.events if e['type'] != 'route.recorded']
                self.review()
                self.validate(False)

    def test_judgment_requires_failed_current_check_and_judge_actor(self):
        self.integrated()
        self.failure('implementation')
        self.route('implementation-fix', 'worker')
        self.validate()
        pristine = copy.deepcopy(self.events)
        for field, value in [('actor', 'worker'), ('verification_ids', ['missing']),
                             ('integration_id', 'missing'), ('evidence_refs', []),
                             ('classification', 'unknown'), ('issue_id', 'missing')]:
            with self.subTest(field=field):
                self.events = copy.deepcopy(pristine)
                event = next(e for e in self.events if e['type'] == 'judgment.recorded')
                (event if field == 'actor' else event['data'])[field] = value
                self.validate(False)

    def test_repair_requires_role_route_and_latest_submission_integration(self):
        self.integrated()
        self.failure('implementation')
        route = self.route('implementation-fix', 'worker')
        self.submit('worker', 'repair', route)
        self.integrate(worker='worker-repair', integration_id='integration-2')
        self.record_phase('implementation')
        self.joint('fresh')
        self.validate()
        pristine = copy.deepcopy(self.events)
        repair = next(e for e in self.events if e['type'] == 'submission.recorded' and e['data']['stage'] == 'repair')
        repair['data']['route_ref'] = 'e2'
        self.validate(False)
        self.events = copy.deepcopy(pristine)
        next(e['data'] for e in self.events if e['type'] == 'integration.recorded' and e['data']['integration_id'] == 'integration-2')['worker_submission'] = 'worker-initial'
        self.validate(False)

    def test_judge_cannot_replace_reviewer(self):
        self.integrated()
        self.joint()
        self.finish()
        self.validate()
        next(e for e in self.events if e['type'] == 'review.recorded')['actor'] = 'judge'
        self.validate(False)

    def test_issue_closure_needs_reviewer_disposition(self):
        self.integrated()
        self.failure('implementation')
        route = self.route('implementation-fix', 'worker')
        self.submit('worker', 'repair', route)
        self.integrate(worker='worker-repair', integration_id='integration-2')
        self.record_phase('implementation')
        evidence = self.joint('fresh')
        self.validate()
        judgment = next(e['id'] for e in self.events if e['type'] == 'judgment.recorded')
        self.add('issue.updated', {'issue_id': 'issue', 'state': 'fixed', 'evidence_refs': [judgment]}, 'judge')
        self.validate(False)
        self.events.pop()
        review = self.review(issue_dispositions={'issue': {'state': 'fixed',
            'rationale': 'Current joint check confirms the requirement', 'evidence_refs': [evidence]}})
        self.add('issue.updated', {'issue_id': 'issue', 'state': 'fixed', 'evidence_refs': [review]})
        self.validate()


    def collect_evidence(self):
        return self.add('cause.recorded', {'cause_id': 'diagnostic-evidence',
            'summary': 'Inspected environment and reproduced the failed command with its required inputs',
            'confidence': 'confirmed', 'evidence_refs': ['e2', 'e3']}, 'scraper')

    def test_environment_requires_new_evidence_and_new_pass(self):
        for classification in ('environment', 'insufficient-evidence'):
            with self.subTest(classification=classification):
                self.begin()
                self.integrated()
                self.joint('old-pass')
                self.failure(classification)
                self.route('evidence-collection', 'scraper')
                self.validate()
                pristine = copy.deepcopy(self.events)
                self.joint('premature-pass')
                self.review()
                self.validate(False)
                self.events = copy.deepcopy(pristine)
                self.collect_evidence()
                collected = copy.deepcopy(self.events)
                self.review()
                self.validate(False)
                self.events = collected
                self.joint('new-pass')
                self.review(verdict='insufficient-evidence', finding_ids=['issue'], gap_ids=['issue'],
                            acceptance_matrix={'R1': {'plan': 'pass', 'code': 'pass', 'evidence': 'fail'}})
                self.validate()

    def test_ambiguous_failure_requires_linked_operator_resolution(self):
        self.integrated()
        judgment = self.failure('ambiguous')
        self.route('operator', 'operator')
        self.validate()
        pristine = copy.deepcopy(self.events)
        self.joint('premature')
        self.validate(False)
        self.events = copy.deepcopy(pristine)
        self.add('authority.recorded', {'scope': 'fixture',
            'requested_phases': ['analysis', 'implementation', 'review'],
            'applicability': 'same scope', 'original_requirements': {'R1': 'source behaves correctly'},
            'resolves_judgment_id': 'judgment',
            'operator_decision': 'Retain the existing requirement and repeat the joint verification'},
            'operator', [judgment])
        self.joint('resolved-pass')
        self.validate()
        resolved = copy.deepcopy(self.events)
        for defect in ('actor', 'link', 'decision'):
            with self.subTest(defect=defect):
                self.events = copy.deepcopy(resolved)
                authority = next(e for e in self.events if e['type'] == 'authority.recorded'
                                 and 'resolves_judgment_id' in e['data'])
                if defect == 'actor':
                    authority['actor'] = 'conductor'
                elif defect == 'link':
                    authority['data']['resolves_judgment_id'] = 'missing'
                else:
                    authority['data']['operator_decision'] = ''
                self.validate(False)

    def test_joint_execution_time_must_follow_integration_and_not_be_future(self):
        self.integrated()
        self.joint()
        self.validate()
        pristine = copy.deepcopy(self.events)
        integration = next(e for e in self.events if e['type'] == 'integration.recorded')
        for performed_at in ('2025-12-31T23:59:59Z', '2027-01-01T00:00:00Z'):
            with self.subTest(performed_at=performed_at):
                self.events = copy.deepcopy(pristine)
                self.events[-1]['data']['performed_at'] = performed_at
                self.validate(False)
        self.events = copy.deepcopy(pristine)
        self.events[-1]['data']['performed_at'] = integration['at']
        self.validate()

    def test_diagnostic_recovery_cannot_republish_old_execution_time(self):
        for classification in ('environment', 'insufficient-evidence'):
            with self.subTest(classification=classification):
                self.begin()
                self.integrated()
                self.joint('old-pass')
                old_time = self.events[-1]['data']['performed_at']
                self.failure(classification)
                judgment_time = self.events[-1]['at']
                self.route('evidence-collection', 'scraper')
                route_time = self.events[-1]['at']
                self.collect_evidence()
                self.joint('recovery')
                self.review(verdict='insufficient-evidence', finding_ids=['issue'], gap_ids=['issue'],
                            acceptance_matrix={'R1': {'plan': 'pass', 'code': 'pass', 'evidence': 'fail'}})
                self.validate()
                pristine = copy.deepcopy(self.events)
                for performed_at in (old_time, judgment_time, route_time):
                    with self.subTest(performed_at=performed_at):
                        self.events = copy.deepcopy(pristine)
                        next(e['data'] for e in self.events if e['type'] == 'verification.recorded'
                             and e['data']['check_id'] == 'recovery')['performed_at'] = performed_at
                        self.validate(False)

    def test_generic_evidence_route_cannot_authorize_implementation_repair(self):
        self.integrated()
        self.joint()
        issue = self.add('issue.opened', {'issue_id': 'issue', 'symptom': 'Needs investigation',
            'requirement_ids': ['R1'], 'evidence_refs': ['e2', 'e3']}, 'reviewer')
        route = self.add('route.recorded', {'gap_id': 'issue', 'route': 'evidence-collection',
            'owner': 'worker', 'reason': 'Collect facts before deciding whether a repair is needed'}, refs=[issue])
        self.validate()
        self.submit('worker', 'repair', route)
        self.validate(False)

    def test_reviewer_directed_repairs_require_fresh_explicit_finding_and_owner(self):
        for role, route_kind in (('worker', 'implementation-fix'), ('tester', 'test-fix')):
            with self.subTest(role=role):
                self.begin()
                self.integrated()
                self.joint()
                for issue_id in ('issue', 'other-issue'):
                    self.add('issue.opened', {'issue_id': issue_id, 'symptom': 'Acceptance defect',
                        'requirement_ids': ['R1'], 'evidence_refs': ['e2', 'e3']}, 'reviewer')
                self.review(verdict='non-conformant', finding_ids=['issue'], gap_ids=['issue'],
                            acceptance_matrix={'R1': {'plan': 'pass', 'code': 'fail', 'evidence': 'pass'}})
                route = self.add('route.recorded', {'gap_id': 'issue', 'route': route_kind,
                    'owner': role, 'reason': 'Repair explicit current reviewer finding', 'review_id': 'review'})
                self.submit(role, 'repair', route)
                self.integrate(worker='worker-repair' if role == 'worker' else 'worker-initial',
                               tester='tester-repair' if role == 'tester' else 'tester-initial',
                               integration_id='integration-2')
                self.record_phase('implementation')
                self.joint('fresh')
                self.validate()
                pristine = copy.deepcopy(self.events)
                defects = ('unrelated', 'stale-time', 'stale-snapshot', 'wrong-actor',
                           'missing-review', 'wrong-owner', 'evidence-route')
                for defect in defects:
                    with self.subTest(defect=defect):
                        self.events = copy.deepcopy(pristine)
                        review = next(e for e in self.events if e['type'] == 'review.recorded')
                        routing = next(e['data'] for e in self.events if e['id'] == route)
                        if defect == 'unrelated':
                            routing['gap_id'] = 'other-issue'
                        elif defect == 'stale-time':
                            review['data']['performed_at'] = '2026-01-01T00:00:00Z'
                        elif defect == 'stale-snapshot':
                            review['data']['snapshot_id'] = '0' * 64
                        elif defect == 'wrong-actor':
                            review['actor'] = 'judge'
                        elif defect == 'missing-review':
                            routing['review_id'] = 'missing'
                        elif defect == 'wrong-owner':
                            routing['owner'] = 'tester' if role == 'worker' else 'worker'
                        else:
                            routing['route'] = 'evidence-collection'
                        self.validate(False)

    def test_test_exemption_requires_analysis_authored_by_analyst(self):
        self.integrated()
        analysis = next(e for e in self.events if e['type'] == 'phase.recorded'
                        and e['data']['phase'] == 'analysis')
        pair = next(e['data'] for e in self.events if e['type'] == 'pair.started')
        pair.update(test_required=False, test_reason='Existing coverage suffices', evidence_refs=[analysis['id']])
        next(e['data'] for e in self.events if e['type'] == 'submission.recorded'
             and e['data']['role'] == 'tester')['changed_paths'] = []
        self.joint()
        self.finish()
        self.validate()
        analysis['actor'] = 'tester'
        self.validate(False)

    def test_no_new_tests_still_requires_analyst_evidence_and_tester_submission(self):
        self.integrated()
        pair = next(e['data'] for e in self.events if e['type'] == 'pair.started')
        analysis = next(e['id'] for e in self.events if e['type'] == 'phase.recorded'
                        and e['data']['phase'] == 'analysis')
        pair.update(test_required=False, test_reason='Existing integration suite covers the change',
                    evidence_refs=[analysis])
        tester = next(e['data'] for e in self.events if e['type'] == 'submission.recorded'
                      and e['data']['role'] == 'tester')
        tester['changed_paths'] = []
        self.joint()
        self.finish()
        self.validate()
        pristine = copy.deepcopy(self.events)
        pair.pop('evidence_refs')
        self.validate(False)
        self.events = pristine
        self.events = [e for e in self.events if not (e['type'] == 'submission.recorded'
                                                     and e['actor'] == 'tester')]
        self.validate(False)


if __name__ == '__main__':
    unittest.main()
