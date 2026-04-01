import io
import json
import os
import logging

import oci
from fdk import response


def handler(ctx, data: io.BytesIO = None):
    try:
        body = {}
        if data:
            body = json.loads(data.getvalue().decode("utf-8"))

        event_data = body.get("data", {})
        additional = event_data.get("additionalDetails", {})

        namespace = additional.get("namespace")
        source_bucket = additional.get("bucketName")
        object_name = event_data.get("resourceName")

        # Only process PDFs
        if not object_name or not object_name.lower().endswith(".pdf"):
            return response.Response(
                ctx,
                response_data=json.dumps({"status": "ignored"}),
                headers={"Content-Type": "application/json"},
            )

        dest_bucket = os.environ["DEST_BUCKET"]
        compartment_id = os.environ["COMPARTMENT_OCID"]
        dest_prefix = os.environ.get("DEST_PREFIX", "ocr-output")

        signer = oci.auth.signers.get_resource_principals_signer()
        client = oci.ai_document.AIServiceDocumentClient({}, signer=signer)

        input_obj = oci.ai_document.models.ObjectLocation(
            namespace_name=namespace,
            bucket_name=source_bucket,
            object_name=object_name,
        )

        job_details = oci.ai_document.models.CreateProcessorJobDetails(
            compartment_id=compartment_id,
            display_name=f"ocr-{object_name}",
            input_location=oci.ai_document.models.ObjectStorageLocations(
                source_type="OBJECT_STORAGE_LOCATIONS",
                object_locations=[input_obj],
            ),
            output_location=oci.ai_document.models.OutputLocation(
                namespace_name=namespace,
                bucket_name=dest_bucket,
                prefix=f"{dest_prefix}/{object_name}",
            ),
            processor_config=oci.ai_document.models.GeneralProcessorConfig(
                processor_type="GENERAL",
                features=[
                    oci.ai_document.models.DocumentTextExtractionFeature(
                        feature_type="TEXT_EXTRACTION",
                        generate_searchable_pdf=True,
                    )
                ],
            ),
        )

        resp = client.create_processor_job(create_processor_job_details=job_details)

        return response.Response(
            ctx,
            response_data=json.dumps({
                "status": "submitted",
                "jobId": resp.data.id
            }),
            headers={"Content-Type": "application/json"},
        )

    except Exception as e:
        logging.exception("Error")
        return response.Response(
            ctx,
            response_data=json.dumps({"error": str(e)}),
            status_code=500,
            headers={"Content-Type": "application/json"},
        )