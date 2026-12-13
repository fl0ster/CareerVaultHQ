import { ExternalLink, Undo2 } from 'lucide-react'
import { RelevanceGauge } from '../jobs/RelevanceMeter.tsx'
import SourcePostmark from '../jobs/SourcePostmark.tsx'
import { tagInfo } from '../companies/tags.ts'
import '../jobs/jobs.css'
import '../companies/tags.css'
import '../applications/applications.css'

/** A made-up job, for the picture only. */
const JOB = {
  title: 'Senior Backend Engineer (Python)',
  company: 'Northwind',
  tag: 'favourite',
  source: 'justjoin.it',
  mode: 'Remote',
  salary: '24 000 – 30 000 PLN / month, gross',
  relevance: 0.72,
}

/**
 * The Jobs inbox's swipe deck (jobs/SwipeDeck.tsx) as a still picture for the landing page:
 * the app's own markup and styles with a made-up job. Nothing in it responds or fetches; the
 * page marks it decorative (aria-hidden) and landing.css turns pointer events off.
 */
export default function SwipeDemo() {
  const tag = tagInfo(JOB.tag)
  return (
    <div className="swipe-deck landing-swipe">
      <div className="swipe-stack" style={{ ['--depth' as string]: 2 }}>
        <div className="swipe-card under" style={{ ['--i' as string]: 2 }} />
        <div className="swipe-card under" style={{ ['--i' as string]: 1 }} />
        <div className="swipe-card top">
          <SourcePostmark source={JOB.source} />
          <div className="swipe-meter">
            <span className="relevance above">
              <RelevanceGauge value={JOB.relevance} />
            </span>
          </div>
          <h3 className="job-title item-title swipe-title">
            {JOB.title}
            <span className="job-link">
              <ExternalLink size={14} />
            </span>
          </h3>
          <div className="job-meta swipe-meta swipe-terms">
            <span>{JOB.mode}</span>
            <span>{JOB.salary}</span>
          </div>
          <div className="job-meta swipe-meta">
            {/* The company pill as CompanyTagBadge draws it with a name, without its controls */}
            <span className="job-company company-tag-wrap">
              <span className={`badge company-tag tag-${tag?.key} app-status-control`}>
                <span className="app-status-main">{tag?.icon}</span>
                <span className="app-status-sep" />
                <span className="company-tag-name">{JOB.company}</span>
              </span>
            </span>
          </div>
        </div>
      </div>
      <div className="swipe-actions">
        <span className="button secondary swipe-btn reject">✕</span>
        <span className="button secondary swipe-btn undo">
          <Undo2 size={18} />
        </span>
        <span className="button swipe-btn accept">✓</span>
      </div>
    </div>
  )
}
