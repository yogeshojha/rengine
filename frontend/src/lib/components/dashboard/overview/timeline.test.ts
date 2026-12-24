import { describe, expect, it } from 'vitest';
import { ActivityKind, ActivityTone } from '$lib/config/dashboard';
import { ROUTES } from '$lib/config/routes';
import type { DashboardEvent } from '$lib/types/dashboard';
import { activityLink, timeline } from './timeline';

const targets = [{ id: 'one', value: 'one.example' }];
const scan = {
	id: 's1',
	project_id: 'project',
	target_id: 'one',
	scope: 'full',
	engine_name: 'Default',
	status: 'running',
	started_at: '2026-06-02T11:40:00Z',
	created_at: '2026-06-02T10:30:00Z'
} as const;
const event: DashboardEvent = {
	at: '2026-06-02T12:00:00Z',
	kind: ActivityKind.Run,
	label: 'Run',
	title: 'one.example run completed',
	detail: null,
	tone: ActivityTone.Neutral,
	scan_id: 's1',
	watch_id: null,
	platform: null,
	handle: null
};

describe('dashboard activity', () => {
	it('limits open runs to the project, target selection and full assessments', () => {
		const { current } = timeline(
			'project',
			targets,
			[
				scan,
				{ ...scan, id: 'other', project_id: 'other' },
				{ ...scan, id: 'two', target_id: 'two' },
				{ ...scan, id: 'focused', scope: 'focused' },
				{
					...scan,
					id: 'newer',
					status: 'pending',
					started_at: null,
					created_at: '2026-06-02T11:50:00Z'
				}
			],
			(id) => (id === 's1' ? 'Collecting results' : undefined),
			[]
		);
		expect(current.map((e) => e.href)).toEqual([ROUTES.scan('newer'), ROUTES.scan('s1')]);
		expect(current[0].label).toBe('Queued');
		expect(current[1].detail).toBe('Default · Collecting results');
	});

	it('shows a just completed run only once when updates arrive out of order', () => {
		const { current, recent } = timeline('project', targets, [scan], () => undefined, [event]);
		expect(current).toHaveLength(0);
		expect(recent.map((e) => e.href)).toEqual([ROUTES.scan('s1')]);
	});

	it('routes events to their source and leaves unlinked events as text', () => {
		expect(activityLink({ ...event, kind: ActivityKind.Intel })).toBe(
			ROUTES.scanTab('s1', 'vulnerabilities')
		);
		expect(activityLink({ ...event, kind: ActivityKind.Watch, watch_id: 'id' })).toBe(
			ROUTES.bountyWatch('id')
		);
		expect(
			activityLink({ ...event, kind: ActivityKind.Program, handle: 'one', platform: 'bugcrowd' })
		).toBe(ROUTES.bountyHub('one', 'bugcrowd'));
		expect(activityLink({ ...event, kind: ActivityKind.Connector })).toBe(ROUTES.connectors());
		expect(activityLink({ ...event, kind: ActivityKind.Feeds })).toBeUndefined();
		expect(activityLink({ ...event, scan_id: null })).toBeUndefined();
	});
});
