"""Build final English competition PDFs. Requires ReportLab (documentation only)."""
from pathlib import Path
import json
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_LEFT
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,PageBreak
from xml.sax.saxutils import escape
D=Path(__file__).resolve().parent
NAVY=colors.HexColor('#1B3048');BURG=colors.HexColor('#873D4B');MUTED=colors.HexColor('#4F6070');LINE=colors.HexColor('#D6D9DE');BG=colors.HexColor('#F1F3F5')
styles={
 'eyebrow':ParagraphStyle('e',fontName='Times-Roman',fontSize=10,leading=12,textColor=BURG,spaceAfter=4),
 'title':ParagraphStyle('t',fontName='Times-Bold',fontSize=32,leading=35,textColor=NAVY,spaceAfter=4),
 'subtitle':ParagraphStyle('s',fontName='Times-Bold',fontSize=17,leading=20,textColor=BURG,spaceAfter=5),
 'h':ParagraphStyle('h',fontName='Times-Bold',fontSize=16,leading=19,textColor=NAVY,spaceBefore=10,spaceAfter=4),
 'b':ParagraphStyle('b',fontName='Times-Roman',fontSize=11.1,leading=13.9,textColor=NAVY,spaceAfter=6),
 'small':ParagraphStyle('sm',fontName='Times-Roman',fontSize=10.2,leading=12.6,textColor=MUTED,spaceAfter=4),
 'cell':ParagraphStyle('c',fontName='Times-Roman',fontSize=10.4,leading=12.6,textColor=NAVY),
 'th':ParagraphStyle('th',fontName='Times-Bold',fontSize=10.4,leading=12.6,textColor=colors.white),
}
def p(text,kind='b'):return Paragraph(text,styles[kind])
def table(headers,rows,widths):
    t=Table([[p(escape(x),'th') for x in headers]]+[[p(escape(x),'cell') for x in row] for row in rows],colWidths=widths,repeatRows=1,hAlign='LEFT')
    t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),NAVY),('ROWBACKGROUNDS',(0,1),(-1,-1),[BG,colors.white]),('VALIGN',(0,0),(-1,-1),'TOP'),('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6),('LINEBELOW',(0,0),(-1,-1),.3,LINE)]));return t

def footer(canvas,doc):
    w,h=A4;canvas.setStrokeColor(LINE);canvas.line(40,h-36,w-40,h-36);canvas.setFont('Times-Bold',9);canvas.setFillColor(BURG);canvas.drawRightString(w-40,h-27,'RESQ AI | ROBOCRAFT 2.0.0');canvas.line(40,36,w-40,36);canvas.setFont('Times-Roman',9);canvas.setFillColor(MUTED);canvas.drawRightString(w-40,24,f'Phase Two | Emergency & Crisis Management | {doc.page}')
def make(name,story):
    doc=SimpleDocTemplate(str(D/name),pagesize=A4,rightMargin=40,leftMargin=40,topMargin=49,bottomMargin=49,title=name.replace('_',' '),author='GeomRavage');doc.build(story,onFirstPage=footer,onLaterPages=footer)

def main():
    results=json.loads((D/'test_results.json').read_text());total=results['check']['integration_passed']+sum(results[k]['passed'] for k in ('check_camera','check_approval','workflow','stage_contract'))
    story=[p('ROBOCRAFT 2.0.0 / PHASE TWO TECHNICAL DESCRIPTION','eyebrow'),p('RESQ AI','title'),p('Intelligent Emergency Detection and Response Agent','subtitle'),p('GeomRavage | Emergency &amp; Crisis Management Track','small'),p('I. System architecture','h'),p('RESQ AI connects simulated road and outdoor cameras to an explainable, human-supervised response agent. It preserves the original Irbid simulation on Windows and provides an independent compact Gazebo world for Ubuntu and Docker. All actions are local test actions.'),
    table(['Component','Connection and responsibility'],[
      ('Gazebo + ROS 2 Jazzy','Three camera zones publish RGB images through the original Irbid relay or ros_gz_bridge. The browser selects simulator scenarios independently of the detector.'),
      ('OpenCV / evidence','Sampled image windows, color and geometry cues, JPEG previews and WebM clips. Uncertain evidence is shown to the operator.'),
      ('Symbolic AI planner','Searches action preconditions/effects to decompose the goal, inspect observations, choose tools and generate a response plan.'),
      ('Tool HTTP process + SQLite','Registry lookup, resource availability, graph routing and transactional department messages; incident and audit history.'),
      ('Website + simulator controller','Review, edit and approve a plan revision; send approved stage commands and wait for acknowledgements before progression.')],[145,370]),
    p('II. Tools and AI engine','h'),p('The agent uses a local symbolic breadth-first planner instead of an LLM, chosen for traceability, deterministic offline execution and low cost. OpenCV supplies observation flags; priority rules then identify service needs. Dijkstra computes routes on a fictional graph. Independent localhost HTTP endpoints query a real SQLite database and record approved test deliveries. Scene labels never enter the camera inference path.'),
    p('III. Human approval','h'),p('The dispatcher sees the incident ID, revision, camera clip, priority, uncertainty, department recommendations, candidate units and estimated routes. Departments can be added or removed with a reason. Every amendment or new hazard creates a revision requiring fresh approval. The server checks explicit confirmation, current evidence, resource availability and a matching approval audit. Rejection sends no new requests.'),
    p('Prototype only: no live emergency dispatch, personal identification, medical diagnosis or operational routing.','small'),PageBreak(),
    p('IMPLEMENTATION / VALIDATION','eyebrow'),p('IV. Scenario lifecycle','h'),
    table(['Observed scene','Expected test plan'],[('Collision (P2)','Medical, traffic/police and vehicle recovery.'),('Collision + fire (P1)','Medical, traffic, firefighting, rescue and vehicle recovery.'),('Shop fire (P1)','Firefighting, rescue and medical.'),('Rollover (P1)','Medical, rescue, traffic and vehicle recovery.'),('Steam / normal','P3 review or no emergency; no automatic dispatch.'),('Escalation / concurrent','New revision for added hazards; separate records across zones.')],[155,360]),
    p('After an approved dispatch, the controller stages responders arriving, traffic control, fire/smoke removal where applicable, synthetic patient transfer, vehicle clearance and departure. Acknowledgements gate each transition. A changed revision pauses subsequent steps; a failed command halts progression. The human inspects fresh footage and explicitly confirms closure. Movement is scripted kinematics and not a validated physical rescue or combustion simulation.'),
    p('V. Completed work and validation limits','h'),p(f'Implemented: scenario controls, camera ingestion, goal planning, editable departments, approval gating, real test inboxes, lifecycle queue, responder model choreography and launch/build configurations. Local execution passed {total} integration, workflow and contract checks, plus 30/30 same-generator priority cases (20/20 emergency cases; 0/10 false emergency flags). Proxy clips and test-controller acknowledgements are not live Gazebo evidence.'),
    p('Not validated: original Irbid full checkout, actual camera rendering/calibration, native Windows execution, Docker build, and full interactive browser test (localhost navigation blocked in the development environment). Team-side live acceptance and genuine recording are mandatory. Real-world detection accuracy and manual time-saving benchmarks remain unmeasured.'),
    p('VI. Data and operating cost','h'),p('Three fictional camera zones, ten test units across five departments, a five-node/six-edge graph and ten scenario commands. Camera windows and incident records are generated during execution. Irbid geographic background follows the original repository attribution (OSM, Microsoft building footprints and Copernicus); compact world is procedural. No real incident or patient data. Estimated incremental monthly software/API cost: JOD 0 on existing hardware; electricity, optional hosting and future deployment excluded.'),
    p('Repository: github.com/Mohammad2005jaradat/RESQ-AI | Local prototype; run instructions in README_FINAL.md and REQUIREMENTS.md.','small')]
    make('GeomRavage_Phase_Two_Technical_Description.pdf',story)
    make('GeomRavage_Phase_Two_Data_Source_Statement.pdf',[
        p('ROBOCRAFT 2.0.0 / DATA SOURCE DECLARATION','eyebrow'),p('RESQ AI','title'),p('Data source and privacy statement','subtitle'),p('GeomRavage | Emergency &amp; Crisis Management Track','small'),p('I. Selected data category','h'),p('<b>Team-generated synthetic data.</b> The operational data consists of fictional simulated events, not actual emergency reports. Irbid geographic background is a separate public map source; the compact world is fully procedural.'),
        table(['Data','Source / actual volume'],[('Simulation scenes','Ten commands; simulated cars, hazards, responders and three camera zones.'),('Resource and routing records','Ten fictional units, five departments, five graph nodes and six edges.'),('Evaluation','30 generated offline clips; generated proxy clips for integration tests. Live clip windows/records are created at runtime; count depends on demonstration.'),('Irbid geography','Original map source notes: OpenStreetMap contributors (ODbL), Microsoft Global ML Building Footprints, modified Copernicus Sentinel-2 and Copernicus GLO-30. See BOXED_IRBID.md for attribution.')],[155,360]),p('II. Privacy and boundaries','h'),p('No real CCTV recordings, identifiable patients, license plates, live emergency messages, contact information or individual health records are required or used by the newly added operational system. All department messages are localhost test transactions. The agent detects scene cues, not identities. No real emergency services are contacted.'),p('III. Verification before submission','h'),p('The original Irbid asset archive was not available for inspection during this update. Review raw OSM metadata and original asset licensing before redistribution; preserve attribution. Exclude private runtime files, credentials and any unnecessary personal metadata. Run privacy_check.py, review its results, and update this declaration if the final data or profile changes.'),p('The Phase One official aggregate statistics are supporting evidence only, not runtime emergency records or training data.','small')])
if __name__=='__main__':main()
