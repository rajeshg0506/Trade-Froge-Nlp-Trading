import json

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from .validators import validate_response
from .generator import AIGenerator
from .parser import AIParser
from .exporter import AIExporter
from .validators import validate_response

class GenerateStrategyView(APIView):

    permission_classes = [IsAuthenticated]

    def post(self, request):

        try:

            description = request.data.get("description", "")

            market = request.data.get("market", "")

            broker = request.data.get("broker", "")

            exchange = request.data.get("exchange", "")

            symbol = request.data.get("symbol", "")

            timeframe = request.data.get("timeframe", "")

            deployment_target = request.data.get("deployment_target", "")

            trading_mode = request.data.get("trading_mode", "Paper")

            position_size = request.data.get("position_size", "Auto")
            risk_pct = request.data.get("risk_pct", 1)

            print("=" * 60)
            print("Incoming Request")
            print(request.data)
            print("=" * 60)

            user_prompt = f"""
Generate a professional institutional-grade trading strategy.

Strategy Description:
{description}

Broker:
{broker}

Market:
{market}

Exchange:
{exchange}

Trading Symbol:
{symbol}

Timeframe:
{timeframe}

Trading Mode:
{trading_mode}

Risk Percentage:
{risk_pct}

Position Size:
{position_size}

The strategy should be suitable for the selected broker and market.

Return ONLY valid JSON.
"""

            generator = AIGenerator()

            raw_response = generator.generate(
                user_prompt=user_prompt,
                deployment_target=deployment_target
            )

            parser = AIParser()

            parsed = parser.parse(
                raw_response,
                deployment_target
            )

            exporter = AIExporter()

            generated_files = exporter.export(
                parsed,
                deployment_target
            )

            print("\nGenerated Files")
            print(generated_files)

            return Response({

                "success": True,

                "message": "Strategy generated successfully.",

                "deployment_target": deployment_target,

                "generated_files": generated_files,

                "result": parsed

            }, status=status.HTTP_200_OK)

        except Exception as e:

            import traceback

            traceback.print_exc()

            return Response({

                "success": False,

                "error": str(e)

            }, status=status.HTTP_400_BAD_REQUEST)