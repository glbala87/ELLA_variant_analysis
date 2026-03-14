from api import schemas
from api.v1 import resources as r
from api.v1.docs import ApiV1Docs
from api.v1.resource import Resource
from flask import Flask
from flask_restful import Api


class ApiV1(object):
    def __init__(self, app: Flask, api: Api):
        self.app = app
        self.api = api
        self.api_v1_docs = ApiV1Docs(app, api)

    def _add_schemas(self):
        """
        Loads our marshmallow schemas into docs.
        """
        self.api_v1_docs.add_schema("Analysis", schemas.AnalysisSchema())
        self.api_v1_docs.add_schema(
            "AnalysisInterpretation", schemas.AnalysisInterpretationSchema()
        )
        self.api_v1_docs.add_schema("AlleleInterpretation", schemas.AlleleInterpretationSchema())
        self.api_v1_docs.add_schema("Interpretation", schemas.AnalysisInterpretationSchema())
        self.api_v1_docs.add_schema("Allele", schemas.AlleleSchema())
        self.api_v1_docs.add_schema("Reference", schemas.ReferenceSchema())
        self.api_v1_docs.add_schema("ReferenceAssessment", schemas.ReferenceAssessmentSchema())
        self.api_v1_docs.add_schema("AlleleAssessment", schemas.AlleleAssessmentSchema())
        self.api_v1_docs.add_schema("AlleleAssessmentInput", schemas.AlleleAssessmentInputSchema())
        self.api_v1_docs.add_schema("AlleleReport", schemas.AlleleReportSchema())
        self.api_v1_docs.add_schema("User", schemas.UserSchema())
        self.api_v1_docs.add_schema("Classification", schemas.ClassificationSchema())
        self.api_v1_docs.add_schema("Rule", schemas.RuleSchema())
        self.api_v1_docs.add_schema("Genepanel", schemas.GenepanelFullSchema())
        self.api_v1_docs.add_schema("Annotation", schemas.AnnotationSchema())
        self.api_v1_docs.add_schema("CustomAnnotation", schemas.CustomAnnotationSchema())
        self.api_v1_docs.add_schema("Genotype", schemas.GenotypeSchema())

    def _add_resource(self, resource: Resource, *paths: str):
        """
        Add resource to both restful api and to docs.
        """
        self.api.add_resource(resource, *paths)
        self.api_v1_docs.add_resource(paths[0], resource)

    def setup_api(self):
        # Expose swagger UI at /api/v1/docs
        # and expose the api spec at /api/v1/specs/
        self.api_v1_docs.init_api_docs("/api/v1/docs", "/api/v1/specs/")

        self._add_schemas()

        # ---------------------------------------------------------------------------------------------------------
        # Rule engine
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(r.acmg.ACMGAlleleResource, "/api/v1/acmg/alleles/")

        self._add_resource(r.acmg.ACMGClassificationResource, "/api/v1/acmg/classifications/")

        self._add_resource(r.acmg_suggest.ACMGSuggestResource, "/api/v1/acmg/suggest/")

        self._add_resource(r.acmg_suggest.ACMGBulkSuggestResource, "/api/v1/acmg/suggest/bulk/")

        # ---------------------------------------------------------------------------------------------------------
        # Entities
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(r.allele.AlleleListResource, "/api/v1/alleles/")

        self._add_resource(r.allele.AlleleByGeneListResource, "/api/v1/alleles/by-gene/")

        self._add_resource(
            r.allele.AlleleAnalysisListResource, "/api/v1/alleles/<int:allele_id>/analyses/"
        )

        self._add_resource(
            r.alleleassessment.AlleleAssessmentResource, "/api/v1/alleleassessments/<int:aa_id>/"
        )

        self._add_resource(
            r.alleleassessment.AlleleAssessmentListResource, "/api/v1/alleleassessments/"
        )

        self._add_resource(r.allelereport.AlleleReportListResource, "/api/v1/allelereports/")

        self._add_resource(
            r.allelereport.AlleleReportResource, "/api/v1/allelereports/<int:ar_id>/"
        )

        # self._add_resource(r.allele.AlleleGenepanelListResource,
        #                   '/api/v1/alleles/<int:allele_id>/genepanels/')

        self._add_resource(r.analysis.AnalysisListResource, "/api/v1/analyses/")

        self._add_resource(r.analysis.AnalysisResource, "/api/v1/analyses/<int:analysis_id>/")

        self._add_resource(r.broadcast.BroadcastResource, "/api/v1/broadcasts/")

        self._add_resource(r.customannotation.CustomAnnotationList, "/api/v1/customannotations/")

        self._add_resource(r.config.ConfigResource, "/api/v1/config/")
        self._add_resource(r.config.AnnotationConfigListResource, "/api/v1/annotationconfigs/")

        self._add_resource(
            r.filterconfig.FilterconfigResource, "/api/v1/filterconfigs/<int:filterconfig_id>"
        )

        self._add_resource(r.geneassessment.GeneAssessmentListResource, "/api/v1/geneassessments/")

        self._add_resource(r.genepanel.GenepanelListResource, "/api/v1/genepanels/")

        self._add_resource(r.genepanel.GenepanelResource, "/api/v1/genepanels/<name>/<version>/")

        self._add_resource(
            r.genepanel.GenepanelStatsResource, "/api/v1/genepanels/<name>/<version>/stats/"
        )

        self._add_resource(r.reference.ReferenceListResource, "/api/v1/references/")

        self._add_resource(
            r.referenceassessment.ReferenceAssessmentResource,
            "/api/v1/referenceassessments/<int:ra_id>/",
        )

        self._add_resource(
            r.referenceassessment.ReferenceAssessmentListResource, "/api/v1/referenceassessments/"
        )

        self._add_resource(r.search.SearchResource, "/api/v1/search/")

        self._add_resource(r.search.SearchOptionsResource, "/api/v1/search/options/")

        self._add_resource(r.ui.ExceptionLog, "/api/v1/ui/exceptionlog/")

        self._add_resource(r.user.UserListResource, "/api/v1/users/")

        self._add_resource(r.user.UserResource, "/api/v1/users/<int:user_id>/")

        # ---------------------------------------------------------------------------------------------------------
        # Overview
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(r.overview.OverviewAlleleResource, "/api/v1/overviews/alleles/")

        self._add_resource(
            r.overview.OverviewAlleleFinalizedResource, "/api/v1/overviews/alleles/finalized/"
        )

        self._add_resource(r.overview.OverviewAnalysisResource, "/api/v1/overviews/analyses/")

        self._add_resource(
            r.overview.OverviewAnalysisFinalizedResource, "/api/v1/overviews/analyses/finalized/"
        )

        self._add_resource(r.overview.OverviewUserStatsResource, "/api/v1/overviews/userstats/")

        # ---------------------------------------------------------------------------------------------------------
        # Annotation
        # ---------------------------------------------------------------------------------------------------------
        self._add_resource(r.annotationjob.AnnotationJob, "/api/v1/import/service/jobs/<int:id>/")

        self._add_resource(r.annotationjob.AnnotationJobList, "/api/v1/import/service/jobs/")

        self._add_resource(
            r.annotationjob.AnnotationServiceRunning, "/api/v1/import/service/running/"
        )

        self._add_resource(r.annotationjob.ImportSamples, "/api/v1/import/service/samples/")

        self._add_resource(
            r.annotationjob.AnnotationJobDeadLetter, "/api/v1/import/service/jobs/dead-letter/"
        )

        self._add_resource(
            r.annotationjob.AnnotationJobRetry, "/api/v1/import/service/jobs/<int:id>/retry/"
        )

        # ---------------------------------------------------------------------------------------------------------
        # Batch
        # ---------------------------------------------------------------------------------------------------------
        self._add_resource(
            r.batch.BatchListResource, "/api/v1/import/service/batches/"
        )

        self._add_resource(
            r.batch.BatchStatusResource,
            "/api/v1/import/service/batches/<string:batch_id>/",
        )

        # ---------------------------------------------------------------------------------------------------------
        # Workflow variant
        # ---------------------------------------------------------------------------------------------------------
        self._add_resource(
            r.workflow.allele.AlleleGenepanelResource,
            "/api/v1/workflows/alleles/<int:allele_id>/genepanels/<gp_name>/<gp_version>/",
        )

        self._add_resource(
            r.workflow.allele.AlleleGenepanelsListResource,
            "/api/v1/workflows/alleles/<int:allele_id>/genepanels/",
        )

        self._add_resource(
            r.workflow.allele.AlleleInterpretationListResource,
            "/api/v1/workflows/alleles/<int:allele_id>/interpretations/",
        )

        self._add_resource(
            r.workflow.allele.AlleleInterpretationResource,
            "/api/v1/workflows/alleles/<int:allele_id>/interpretations/<int:interpretation_id>/",
        )

        self._add_resource(
            r.workflow.allele.AlleleInterpretationAllelesListResource,
            "/api/v1/workflows/alleles/<int:allele_id>/interpretations/<int:interpretation_id>/alleles/",
        )

        self._add_resource(
            r.workflow.allele.AlleleActionStartResource,
            "/api/v1/workflows/alleles/<int:allele_id>/actions/start/",
        )

        self._add_resource(
            r.workflow.allele.AlleleActionMarkInterpretationResource,
            "/api/v1/workflows/alleles/<int:allele_id>/actions/markinterpretation/",
        )

        self._add_resource(
            r.workflow.allele.AlleleActionMarkReviewResource,
            "/api/v1/workflows/alleles/<int:allele_id>/actions/markreview/",
        )

        self._add_resource(
            r.workflow.allele.AlleleActionFinalizeResource,
            "/api/v1/workflows/alleles/<int:allele_id>/actions/finalize/",
            "/api/v1/workflows/alleles/<int:allele_id>/snapshots/",
        )

        self._add_resource(
            r.workflow.allele.AlleleActionFinalizeAlleleResource,
            "/api/v1/workflows/alleles/<int:allele_id>/actions/finalizeallele/",
        )

        self._add_resource(
            r.workflow.allele.AlleleActionOverrideResource,
            "/api/v1/workflows/alleles/<int:allele_id>/actions/override/",
        )

        self._add_resource(
            r.workflow.allele.AlleleActionReopenResource,
            "/api/v1/workflows/alleles/<int:allele_id>/actions/reopen/",
        )

        self._add_resource(
            r.workflow.allele.AlleleCollisionResource,
            "/api/v1/workflows/alleles/<int:allele_id>/collisions/",
        )

        self._add_resource(
            r.workflow.allele.AlleleInterpretationLogListResource,
            "/api/v1/workflows/alleles/<int:allele_id>/logs/",
        )

        self._add_resource(
            r.workflow.allele.AlleleInterpretationLogResource,
            "/api/v1/workflows/alleles/<int:allele_id>/logs/<int:log_id>/",
        )

        # ---------------------------------------------------------------------------------------------------------
        # Workflow analysis
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(
            r.workflow.analysis.AnalysisStatsResource,
            "/api/v1/workflows/analyses/<int:analysis_id>/stats/",
        )

        self._add_resource(
            r.workflow.analysis.AnalysisInterpretationListResource,
            "/api/v1/workflows/analyses/<int:analysis_id>/interpretations/",
        )

        self._add_resource(
            r.workflow.analysis.AnalysisGenepanelResource,
            "/api/v1/workflows/analyses/<int:analysis_id>/genepanels/<gp_name>/<gp_version>/",
        )

        self._add_resource(
            r.workflow.analysis.AnalysisInterpretationResource,
            "/api/v1/workflows/analyses/<int:analysis_id>/interpretations/<int:interpretation_id>/",
        )

        self._add_resource(
            r.workflow.analysis.AnalysisInterpretationFinishAllowedResource,
            "/api/v1/workflows/analyses/<int:analysis_id>/interpretations/<int:interpretation_id>/finishallowed",
        )

        self._add_resource(
            r.workflow.analysis.AnalysisInterpretationFilteredAlleles,
            "/api/v1/workflows/analyses/<int:analysis_id>/interpretations/<int:interpretation_id>/filteredalleles/",
        )

        self._add_resource(
            r.workflow.analysis.AnalysisInterpretationAllelesListResource,
            "/api/v1/workflows/analyses/<int:analysis_id>/interpretations/<int:interpretation_id>/alleles/",
        )

        self._add_resource(
            r.workflow.analysis.AnalysisActionStartResource,
            "/api/v1/workflows/analyses/<int:analysis_id>/actions/start/",
        )

        self._add_resource(
            r.workflow.analysis.AnalysisActionMarkNotReadyResource,
            "/api/v1/workflows/analyses/<int:analysis_id>/actions/marknotready/",
        )

        self._add_resource(
            r.workflow.analysis.AnalysisActionMarkInterpretationResource,
            "/api/v1/workflows/analyses/<int:analysis_id>/actions/markinterpretation/",
        )

        self._add_resource(
            r.workflow.analysis.AnalysisActionMarkReviewResource,
            "/api/v1/workflows/analyses/<int:analysis_id>/actions/markreview/",
        )

        self._add_resource(
            r.workflow.analysis.AnalysisActionMarkMedicalReviewResource,
            "/api/v1/workflows/analyses/<int:analysis_id>/actions/markmedicalreview/",
        )

        self._add_resource(
            r.workflow.analysis.AnalysisActionFinalizeResource,
            "/api/v1/workflows/analyses/<int:analysis_id>/actions/finalize/",
            "/api/v1/workflows/analyses/<int:analysis_id>/snapshots/",
        )

        self._add_resource(
            r.workflow.analysis.AnalysisActionFinalizeAlleleResource,
            "/api/v1/workflows/analyses/<int:analysis_id>/actions/finalizeallele/",
        )

        self._add_resource(
            r.workflow.analysis.AnalysisActionOverrideResource,
            "/api/v1/workflows/analyses/<int:analysis_id>/actions/override/",
        )

        self._add_resource(
            r.workflow.analysis.AnalysisActionReopenResource,
            "/api/v1/workflows/analyses/<int:analysis_id>/actions/reopen/",
        )

        self._add_resource(
            r.workflow.analysis.AnalysisCollisionResource,
            "/api/v1/workflows/analyses/<int:analysis_id>/collisions/",
        )

        self._add_resource(
            r.workflow.analysis.AnalysisInterpretationLogListResource,
            "/api/v1/workflows/analyses/<int:analysis_id>/logs/",
        )

        self._add_resource(
            r.workflow.analysis.AnalysisInterpretationLogResource,
            "/api/v1/workflows/analyses/<int:analysis_id>/logs/<int:log_id>/",
        )

        self._add_resource(
            r.workflow.analysis.AnalysisFilterConfigResource,
            "/api/v1/workflows/analyses/<int:analysis_id>/filterconfigs/",
        )

        # ---------------------------------------------------------------------------------------------------------
        # Workflow other
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(
            r.workflow.similaralleles.SimilarAllelesResource,
            "/api/v1/workflows/similar_alleles/<genepanel_name>/<genepanel_version>/",
        )

        # ---------------------------------------------------------------------------------------------------------
        # Security
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(r.user.LoginResource, "/api/v1/users/actions/login/")

        self._add_resource(r.user.LogoutResource, "/api/v1/users/actions/logout/")

        self._add_resource(r.user.ChangePasswordResource, "/api/v1/users/actions/changepassword/")

        self._add_resource(r.user.CurrentUser, "/api/v1/users/currentuser/")

        # ---------------------------------------------------------------------------------------------------------
        # API Keys
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(
            r.apikeys.ApiKeyListResource, "/api/v1/users/<int:user_id>/apikeys/"
        )

        self._add_resource(
            r.apikeys.ApiKeyDetailResource,
            "/api/v1/users/<int:user_id>/apikeys/<int:key_id>/",
        )

        # ---------------------------------------------------------------------------------------------------------
        # Attachments
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(
            r.attachment.AttachmentResource,
            "/api/v1/attachments/upload/",
            "/api/v1/attachments/<int:attachment_id>",
        )

        self._add_resource(r.attachment.AttachmentListResource, "/api/v1/attachments/")

        self._add_resource(
            r.attachment.AnalysisAttachmentResource,
            "/api/v1/attachments/analyses/<int:analysis_id>/<int:index>/",
        )

        # ---------------------------------------------------------------------------------------------------------
        # IGV
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(r.igvcfg.AnalysisTrackList, "/api/v1/igv/tracks/<int:analysis_id>/")

        self._add_resource(r.igvtracks.IgvResource, "/api/v1/igv/<filename>")

        self._add_resource(r.igvtracks.IgvSearchResource, "/api/v1/igv/search/")

        self._add_resource(
            r.igvtracks.GenepanelBedResource,
            "/api/v1/igv/tracks/dynamic/genepanel/<gp_name>/<gp_version>/",
        )

        self._add_resource(
            r.igvtracks.ClassificationResource, "/api/v1/igv/tracks/dynamic/classifications/"
        )

        self._add_resource(
            r.igvtracks.AnalysisVariantTrack,
            "/api/v1/igv/tracks/dynamic/variants/<int:analysis_id>/",
        )

        self._add_resource(
            r.igvtracks.RegionsOfInterestTrack,
            "/api/v1/igv/tracks/dynamic/regions_of_interest/<int:analysis_id>/",
        )

        self._add_resource(r.igvtracks.StaticTrack, "/api/v1/igv/tracks/static/<filepath>")

        self._add_resource(
            r.igvtracks.AnalysisTrack, "/api/v1/igv/tracks/analyses/<int:analysis_id>/<filename>"
        )

        # ---------------------------------------------------------------------------------------------------------
        # Anno (integrated annotation service)
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(
            r.anno_resources.AnnoAnnotateResource, "/api/v1/anno/annotate/"
        )

        self._add_resource(
            r.anno_resources.AnnoStatusResource,
            "/api/v1/anno/status/",
            "/api/v1/anno/status/<int:id>",
        )

        self._add_resource(
            r.anno_resources.AnnoConvertResource, "/api/v1/anno/convert/"
        )

        self._add_resource(
            r.anno_resources.AnnoProcessResource, "/api/v1/anno/process/<int:id>"
        )

        self._add_resource(
            r.anno_resources.AnnoCancelResource, "/api/v1/anno/cancel/<int:id>"
        )

        self._add_resource(
            r.anno_resources.AnnoDeleteResource, "/api/v1/anno/delete/<int:id>"
        )

        self._add_resource(
            r.anno_resources.AnnoDebugResource, "/api/v1/anno/debug/<int:id>"
        )

        self._add_resource(
            r.anno_resources.AnnoDiagnoseResource, "/api/v1/anno/diagnose"
        )

        self._add_resource(
            r.anno_resources.AnnoConfigResource, "/api/v1/anno/config"
        )

        self._add_resource(
            r.anno_resources.AnnoListSamplesResource, "/api/v1/anno/samples"
        )

        self._add_resource(
            r.anno_resources.AnnoAnnotateSampleResource, "/api/v1/anno/samples/annotate"
        )

        self._add_resource(
            r.anno_resources.AnnoResetResource, "/api/v1/anno/reset"
        )

        # ---------------------------------------------------------------------------------------------------------
        # Cache management
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(
            r.cache_resources.CacheStatsResource, "/api/v1/cache/stats/"
        )

        self._add_resource(
            r.cache_resources.CacheClearResource, "/api/v1/cache/clear/"
        )

        # ---------------------------------------------------------------------------------------------------------
        # Webhooks
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(
            r.webhooks.WebhookListResource, "/api/v1/webhooks/"
        )

        self._add_resource(
            r.webhooks.WebhookTestResource, "/api/v1/webhooks/test/"
        )

        # ---------------------------------------------------------------------------------------------------------
        # Metrics
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(
            r.metrics.MetricsResource, "/api/v1/metrics"
        )

        # ---------------------------------------------------------------------------------------------------------
        # External Database Sync
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(
            r.sync.SyncStatusResource, "/api/v1/sync/status/"
        )

        self._add_resource(
            r.sync.SyncTriggerResource, "/api/v1/sync/trigger/<string:source>/"
        )

        # ---------------------------------------------------------------------------------------------------------
        # Server-Sent Events (SSE)
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(
            r.sse.JobStreamResource, "/api/v1/import/service/jobs/<int:id>/stream/"
        )

        # ---------------------------------------------------------------------------------------------------------
        # Conflict Detection
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(
            r.conflicts.ConflictListResource, "/api/v1/conflicts/"
        )

        self._add_resource(
            r.conflicts.ConflictDetailResource, "/api/v1/conflicts/alleles/<int:allele_id>/"
        )

        # ---------------------------------------------------------------------------------------------------------
        # Deduplication
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(
            r.dedup.DedupCheckResource, "/api/v1/dedup/check/"
        )

        # ---------------------------------------------------------------------------------------------------------
        # Export
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(
            r.export.ExportAnalysisResource, "/api/v1/export/analyses/<int:analysis_id>/"
        )

        # ---------------------------------------------------------------------------------------------------------
        # Audit Trail & Compliance Logging
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(
            r.audit.AuditLogListResource, "/api/v1/audit/"
        )

        self._add_resource(
            r.audit.AuditLogExportResource, "/api/v1/audit/export/"
        )

        # ---------------------------------------------------------------------------------------------------------
        # VCF Quality Control
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(
            r.qc.VCFQualityCheckResource, "/api/v1/qc/vcf/"
        )

        self._add_resource(
            r.qc.QCThresholdsResource, "/api/v1/qc/thresholds/"
        )

        # ---------------------------------------------------------------------------------------------------------
        # Dashboard & Analytics
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(
            r.dashboard.DashboardResource, "/api/v1/dashboard/"
        )

        self._add_resource(
            r.dashboard.AnalystStatsResource, "/api/v1/dashboard/analysts/"
        )

        # ---------------------------------------------------------------------------------------------------------
        # Email Notifications
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(
            r.email.EmailTestResource, "/api/v1/email/test/"
        )

        self._add_resource(
            r.email.EmailConfigResource, "/api/v1/email/config/"
        )

        # ---------------------------------------------------------------------------------------------------------
        # Variant Notes & Comments
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(
            r.variant_notes.VariantNoteListResource,
            "/api/v1/alleles/<int:allele_id>/notes/",
        )

        self._add_resource(
            r.variant_notes.VariantNoteResource,
            "/api/v1/alleles/<int:allele_id>/notes/<int:note_id>/",
        )

        # ---------------------------------------------------------------------------------------------------------
        # Saved Filters & Search Presets
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(
            r.saved_filters.SavedFilterListResource, "/api/v1/filters/"
        )

        self._add_resource(
            r.saved_filters.SavedFilterResource, "/api/v1/filters/<int:filter_id>/"
        )

        # ---------------------------------------------------------------------------------------------------------
        # Family Analysis (Trio/Pedigree)
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(
            r.family.FamilyAnalysisResource, "/api/v1/family/analyze/"
        )

        self._add_resource(
            r.family.CompoundHetResource, "/api/v1/family/compound-hets/"
        )

        # ---------------------------------------------------------------------------------------------------------
        # Bulk Actions
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(
            r.bulk_actions.BulkClassifyResource, "/api/v1/bulk/classify/"
        )

        self._add_resource(
            r.bulk_actions.BulkReviewResource, "/api/v1/bulk/review/"
        )

        # ---------------------------------------------------------------------------------------------------------
        # Annotation Version Tracking
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(
            r.annotation_versions.AnnotationVersionListResource,
            "/api/v1/annotation-versions/",
        )

        self._add_resource(
            r.annotation_versions.AnnotationVersionResource,
            "/api/v1/annotation-versions/<int:job_id>/",
        )

        # ---------------------------------------------------------------------------------------------------------
        # Variant Sharing Network (GA4GH Beacon)
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(
            r.beacon.BeaconInfoResource, "/api/v1/beacon/"
        )

        self._add_resource(
            r.beacon.BeaconQueryResource, "/api/v1/beacon/query"
        )

        self._add_resource(
            r.clinvar_export.ClinVarExportResource, "/api/v1/clinvar/export/"
        )

        # ---------------------------------------------------------------------------------------------------------
        # Literature Auto-Search
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(
            r.literature.LiteratureSearchResource, "/api/v1/literature/search/"
        )

        self._add_resource(
            r.literature.LiteratureVariantResource,
            "/api/v1/literature/alleles/<int:allele_id>/",
        )

        # ---------------------------------------------------------------------------------------------------------
        # Reference Genome Build Support (GRCh38 Liftover)
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(
            r.liftover.LiftoverResource, "/api/v1/liftover/"
        )

        self._add_resource(
            r.liftover.LiftoverSingleResource, "/api/v1/liftover/single/"
        )

        # ---------------------------------------------------------------------------------------------------------
        # CNV/SV Integration
        # ---------------------------------------------------------------------------------------------------------

        self._add_resource(
            r.cnv.CNVAnnotateResource, "/api/v1/cnv/annotate/"
        )

        self._add_resource(
            r.cnv.CNVClassifyResource, "/api/v1/cnv/classify/"
        )

        self._add_resource(
            r.cnv.CNVOverlapResource, "/api/v1/cnv/overlap/"
        )

        self._add_resource(
            r.cnv.CNVStatsResource, "/api/v1/cnv/stats/"
        )

        self._add_resource(
            r.cnv.CNVBreakpointResource, "/api/v1/cnv/breakpoints/"
        )

        self._add_resource(
            r.cnv.SVTypesResource, "/api/v1/cnv/types/"
        )
